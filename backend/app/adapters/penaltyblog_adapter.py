"""
Poisson prediction adapter
Currently using simplified Poisson model
TODO: Replace with penaltyblog package once historical data is available

Based on Dixon-Coles model parameters from reference implementation
"""
import logging
import math
from typing import Dict, Any
from scipy.stats import poisson
import numpy as np

logger = logging.getLogger(__name__)

HOME_ADVANTAGE = 1.3
LEAGUE_AVG_GOALS = 2.7
MAX_GOALS = 6

TEAM_STRENGTH = {
    "FCSB": {"attack": 1.2, "defense": 0.8},
    "CFR Cluj": {"attack": 1.15, "defense": 0.85},
    "Universitatea Craiova": {"attack": 1.0, "defense": 1.0},
    "Rapid București": {"attack": 0.95, "defense": 1.05},
    "Sepsi OSK": {"attack": 0.9, "defense": 1.1},
    "Petrolul Ploiești": {"attack": 0.85, "defense": 1.15},
    "Farul Constanța": {"attack": 0.9, "defense": 1.1},
    "Dinamo București": {"attack": 1.05, "defense": 0.95},
    "UTA Arad": {"attack": 0.85, "defense": 1.15},
    "FC Botoșani": {"attack": 0.8, "defense": 1.2},
    "Oțelul Galați": {"attack": 0.85, "defense": 1.15},
    "FC Hermannstadt": {"attack": 0.8, "defense": 1.2},
}

def get_team_strength(team_name: str) -> Dict[str, float]:
    """
    Get team strength parameters
    Returns default if team not found

    Args:
        team_name: Name of the team

    Returns:
        Dictionary with attack and defense ratings
    """
    return TEAM_STRENGTH.get(team_name, {"attack": 1.0, "defense": 1.0})

def calculate_expected_goals(
    home_team: str,
    away_team: str
) -> tuple[float, float]:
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
        LEAGUE_AVG_GOALS / 2 *
        HOME_ADVANTAGE *
        home_strength["attack"] *
        away_strength["defense"]
    )

    expected_away_goals = (
        LEAGUE_AVG_GOALS / 2 *
        away_strength["attack"] *
        home_strength["defense"]
    )

    logger.debug(
        f"Expected goals: {home_team} {expected_home_goals:.2f} - "
        f"{expected_away_goals:.2f} {away_team}"
    )

    return expected_home_goals, expected_away_goals

def calculate_match_probabilities(
    expected_home_goals: float,
    expected_away_goals: float,
    max_goals: int = MAX_GOALS
) -> Dict[str, float]:
    """
    Calculate match outcome probabilities using Poisson distribution

    Args:
        expected_home_goals: Expected goals for home team (λ_home)
        expected_away_goals: Expected goals for away team (λ_away)
        max_goals: Maximum goals to consider in simulation

    Returns:
        Dictionary with probabilities for home_win, draw, away_win
    """
    prob_home_win = 0.0
    prob_draw = 0.0
    prob_away_win = 0.0

    for home_goals in range(max_goals + 1):
        for away_goals in range(max_goals + 1):
            prob_score = (
                poisson.pmf(home_goals, expected_home_goals) *
                poisson.pmf(away_goals, expected_away_goals)
            )

            if home_goals > away_goals:
                prob_home_win += prob_score
            elif home_goals == away_goals:
                prob_draw += prob_score
            else:
                prob_away_win += prob_score

    total = prob_home_win + prob_draw + prob_away_win
    if total > 0:
        prob_home_win /= total
        prob_draw /= total
        prob_away_win /= total

    logger.debug(
        f"Probabilities: Home {prob_home_win:.3f}, "
        f"Draw {prob_draw:.3f}, Away {prob_away_win:.3f}"
    )

    return {
        "home_win": prob_home_win,
        "draw": prob_draw,
        "away_win": prob_away_win
    }

def calculate_most_likely_score(
    expected_home_goals: float,
    expected_away_goals: float,
    max_goals: int = 5
) -> tuple[int, int, float]:
    """
    Find the most likely scoreline

    Args:
        expected_home_goals: Expected home goals
        expected_away_goals: Expected away goals
        max_goals: Maximum goals to check

    Returns:
        Tuple of (home_score, away_score, probability)
    """
    max_prob = 0.0
    most_likely_home = 0
    most_likely_away = 0

    for home_goals in range(max_goals + 1):
        for away_goals in range(max_goals + 1):
            prob = (
                poisson.pmf(home_goals, expected_home_goals) *
                poisson.pmf(away_goals, expected_away_goals)
            )
            if prob > max_prob:
                max_prob = prob
                most_likely_home = home_goals
                most_likely_away = away_goals

    return most_likely_home, most_likely_away, max_prob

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

    expected_home_goals, expected_away_goals = calculate_expected_goals(
        home_team, away_team
    )

    probabilities = calculate_match_probabilities(
        expected_home_goals, expected_away_goals
    )

    most_likely_home, most_likely_away, score_prob = calculate_most_likely_score(
        expected_home_goals, expected_away_goals
    )

    return {
        "probabilities": probabilities,
        "expected_score": f"{expected_home_goals:.1f} - {expected_away_goals:.1f}",
        "expected_home_goals": round(expected_home_goals, 2),
        "expected_away_goals": round(expected_away_goals, 2),
        "most_likely_score": f"{most_likely_home}-{most_likely_away}",
        "most_likely_score_probability": round(score_prob * 100, 1)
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
