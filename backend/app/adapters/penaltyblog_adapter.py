"""
Poisson prediction adapter
Currently using simplified Poisson model
TODO: Replace with penaltyblog package once historical data is available

Based on Dixon-Coles model parameters from reference implementation
"""

import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Tuple

from scipy.stats import poisson

from app.config import settings

logger = logging.getLogger(__name__)

# Dixon-Coles default rho parameter
# Typically estimated from historical data, -0.13 is a common empirical value
DEFAULT_RHO = -0.13


def dixon_coles_tau_correction(
    home_goals: int,
    away_goals: int,
    expected_home: float,
    expected_away: float,
    rho: float = DEFAULT_RHO,
) -> float:
    """
    Apply Dixon-Coles correction factor for low-scoring games.

    The standard Poisson model assumes independence between home and away goals.
    Dixon-Coles (1997) introduced a correction factor (tau) for low-scoring games
    (0-0, 0-1, 1-0, 1-1) where this independence assumption is weakest.

    The correction adjusts for the observed correlation between home and away
    scoring in low-scoring matches, which tends to be negative (if one team
    scores few goals, the other is also more likely to score few).

    Args:
        home_goals: Actual or expected home goals (0 or 1 for correction)
        away_goals: Actual or expected away goals (0 or 1 for correction)
        expected_home: Lambda (expected) for home team
        expected_away: Lambda (expected) for away team
        rho: Correlation parameter (typically -0.13 to -0.03)

    Returns:
        Tau correction factor (multiply with Poisson probability)
    """
    if home_goals == 0 and away_goals == 0:
        # 0-0: Both defenses stronger than expected
        return 1 - expected_home * expected_away * rho
    elif home_goals == 0 and away_goals == 1:
        # 0-1: Away attack/home defense interaction
        return 1 + expected_home * rho
    elif home_goals == 1 and away_goals == 0:
        # 1-0: Home attack/away defense interaction
        return 1 + expected_away * rho
    elif home_goals == 1 and away_goals == 1:
        # 1-1: Both score exactly 1
        return 1 - rho
    else:
        # No correction for higher-scoring games
        return 1.0


# Replace static TEAM_STRENGTH with dynamic loading
_team_ratings_cache = None
_cache_time = None


def load_team_ratings() -> Dict[str, Dict[str, float]]:
    """Load team ratings from JSON file."""
    ratings_file = Path(__file__).parent.parent / "data" / "team_ratings.json"

    if not ratings_file.exists():
        logger.warning(f"Team ratings file not found: {ratings_file}")
        return {}

    try:
        with open(ratings_file) as f:
            data: Dict[str, Dict[str, float]] = json.load(f)
        logger.info(f"Loaded ratings for {len(data)} teams")
        return data
    except Exception as e:
        logger.error(f"Error loading team ratings: {e}")
        return {}


def get_team_strength(team_name: str) -> Dict[str, float]:
    """
    Get team strength parameters
    Returns default if team not found or no dynamic data

    Args:
        team_name: Name of the team

    Returns:
        Dictionary with attack and defense ratings
    """
    global _team_ratings_cache, _cache_time

    # Reload ratings every hour
    now = datetime.now(timezone.utc)
    if (
        _team_ratings_cache is None
        or _cache_time is None
        or (now - _cache_time).total_seconds() > 3600
    ):
        _team_ratings_cache = load_team_ratings()
        _cache_time = now

    # Use dynamic ratings if available
    if _team_ratings_cache and team_name in _team_ratings_cache:
        return _team_ratings_cache[team_name]

    # Fallback to defaults or static list if needed (omitted for brevity as we want dynamic)
    return {"attack": 1.0, "defense": 1.0}


def calculate_expected_goals(home_team: str, away_team: str) -> tuple[float, float]:
    """
    Calculate expected goals using Poisson distribution

    Formula:
    λ_home = League_Avg × Home_Advantage × Home_Attack × Away_Defense
    λ_away = League_Avg × Away_Attack × Home_Defense

    Args:
        home_team: Home team name
        away_team: Away team name

    Returns:
        Tuple of (expected_home_goals, expected_away_goals)
    """
    home_strength = get_team_strength(home_team)
    away_strength = get_team_strength(away_team)

    expected_home_goals = (
        settings.league_avg_goals
        / 2
        * settings.home_advantage
        * home_strength["attack"]
        * away_strength["defense"]
    )

    expected_away_goals = (
        settings.league_avg_goals / 2 * away_strength["attack"] * home_strength["defense"]
    )

    logger.debug(
        f"Expected goals: {home_team} {expected_home_goals:.2f} - "
        f"{expected_away_goals:.2f} {away_team}"
    )

    return expected_home_goals, expected_away_goals


@lru_cache(maxsize=256)
def _calculate_poisson_grid(
    expected_home: float,
    expected_away: float,
    max_goals: int,
    apply_dixon_coles: bool = True,
) -> Tuple[float, float, float, int, int]:
    """
    Calculate Poisson probabilities with caching and optional Dixon-Coles correction.

    The Dixon-Coles correction adjusts probabilities for low-scoring outcomes
    (0-0, 0-1, 1-0, 1-1) where the independence assumption of Poisson is weakest.

    Returns: (home_win_prob, draw_prob, away_win_prob, most_likely_home, most_likely_away)
    """
    # Round to 2 decimals for cache key efficiency
    expected_home = round(expected_home, 2)
    expected_away = round(expected_away, 2)

    prob_home_win = 0.0
    prob_draw = 0.0
    prob_away_win = 0.0
    max_prob = 0.0
    most_likely_home = 0
    most_likely_away = 0

    # Single pass through grid (combines both calculations)
    for home_goals in range(max_goals + 1):
        home_pmf = poisson.pmf(home_goals, expected_home)

        for away_goals in range(max_goals + 1):
            away_pmf = poisson.pmf(away_goals, expected_away)
            prob_score = home_pmf * away_pmf

            # Apply Dixon-Coles correction for low-scoring outcomes
            if apply_dixon_coles:
                tau = dixon_coles_tau_correction(
                    home_goals, away_goals, expected_home, expected_away
                )
                prob_score *= tau

            # Accumulate probabilities
            if home_goals > away_goals:
                prob_home_win += prob_score
            elif home_goals == away_goals:
                prob_draw += prob_score
            else:
                prob_away_win += prob_score

            # Track most likely scoreline
            if prob_score > max_prob:
                max_prob = prob_score
                most_likely_home = home_goals
                most_likely_away = away_goals

    # Normalize
    total = prob_home_win + prob_draw + prob_away_win
    if total > 0:
        prob_home_win /= total
        prob_draw /= total
        prob_away_win /= total

    return (prob_home_win, prob_draw, prob_away_win, most_likely_home, most_likely_away)


def calculate_match_probabilities(
    expected_home_goals: float, expected_away_goals: float, max_goals: int = 0
) -> Dict[str, float]:
    """
    Calculate match outcome probabilities using Poisson distribution

    Args:
        expected_home_goals: Expected goals for home team (λ_home)
        expected_away_goals: Expected goals for away team (λ_away)
        max_goals: Maximum goals to consider in simulation. If 0, use settings.max_goals.

    Returns:
        Dictionary with probabilities for home_win, draw, away_win
    """
    if max_goals == 0:
        max_goals = settings.max_goals

    prob_home, prob_draw, prob_away, _, _ = _calculate_poisson_grid(
        expected_home_goals, expected_away_goals, max_goals
    )

    return {"home_win": prob_home, "draw": prob_draw, "away_win": prob_away}


def predict_match(home_team: str, away_team: str) -> Dict[str, Any]:
    """
    Predict match outcome using Poisson distribution

    This is a simplified implementation. In production, this would use:
    - penaltyblog package with Dixon-Coles model
    - Historical match data for parameter estimation
    - Time decay weighting for recent matches
    - Dixon-Coles tau correction for low scores

    Args:
        home_team: Home team name
        away_team: Away team name

    Returns:
        Dictionary containing:
        - probabilities: Dict with home_win, draw, away_win
        - expected_score: String like "1.4 - 0.9"
        - expected_home_goals: Float
        - expected_away_goals: Float
        - most_likely_score: String like "1-1"
    """
    logger.info(f"Predicting: {home_team} vs {away_team}")

    expected_home_goals, expected_away_goals = calculate_expected_goals(home_team, away_team)

    # Use cached calculation
    prob_home, prob_draw, prob_away, likely_home, likely_away = _calculate_poisson_grid(
        expected_home_goals, expected_away_goals, settings.max_goals
    )

    # Calculate probability of most likely score (separate calculation but fast)
    score_prob = poisson.pmf(likely_home, expected_home_goals) * poisson.pmf(
        likely_away, expected_away_goals
    )

    return {
        "probabilities": {"home_win": prob_home, "draw": prob_draw, "away_win": prob_away},
        "expected_score": f"{expected_home_goals:.1f} - {expected_away_goals:.1f}",
        "expected_home_goals": round(expected_home_goals, 2),
        "expected_away_goals": round(expected_away_goals, 2),
        "most_likely_score": f"{likely_home}-{likely_away}",
        "most_likely_score_probability": round(score_prob * 100, 1),
    }


def validate_probabilities(probabilities: Dict[str, float]) -> bool:
    """
    Validate that probabilities sum to approximately 1.0

    Args:
        probabilities: Dictionary of probabilities

    Returns:
        True if valid, False otherwise
    """
    total = sum(probabilities.values())
    is_valid = abs(total - 1.0) < 0.01

    if not is_valid:
        logger.warning(f"Probabilities sum to {total:.3f}, expected ~1.0")

    return is_valid
