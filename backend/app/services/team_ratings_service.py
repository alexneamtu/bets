"""
Service to calculate team ratings from historical odds data.

Uses accumulated match data to derive team strength parameters
based on market-implied probabilities from bookmaker odds.
"""

import json
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.db.session import get_session
from app.repositories.match_cache_repository import MatchCacheRepository

logger = logging.getLogger(__name__)

# Output file for ratings
RATINGS_FILE = Path(__file__).parent.parent / "data" / "team_ratings.json"


def odds_to_probability(odds: float) -> float:
    """Convert decimal odds to implied probability."""
    if odds <= 1.0:
        return 0.0
    return 1.0 / odds


async def calculate_team_ratings_from_history() -> dict[str, dict[str, float]]:
    """
    Calculate team ratings from historical match odds.

    Uses market-implied probabilities to estimate team strength:
    - Teams with consistently low odds (favorites) get higher ratings
    - Attack rating derived from average win probability when playing at home
    - Defense rating derived from average opponent win probability when playing away

    Returns:
        Dictionary of team ratings: {team_name: {"attack": float, "defense": float}}
    """
    # Load matches from database
    matches: list[dict[str, Any]] = []
    try:
        async with get_session() as session:
            repo = MatchCacheRepository(session)
            matches, _ = await repo.load_matches("football")
    except Exception as e:
        logger.error(f"Failed to load matches from database: {e}")
        return {}

    if not matches:
        logger.warning("No historical matches found in cache")
        return {}

    logger.info(f"Calculating ratings from {len(matches)} historical matches")

    # Collect data per team
    team_data: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"home_win_probs": [], "away_win_probs": [], "concede_probs": []}
    )

    for match in matches:
        home_team: str | None = match.get("home_team")
        away_team: str | None = match.get("away_team")
        home_odds = match.get("home_win_odds", 0)
        away_odds = match.get("away_win_odds", 0)

        # Skip invalid matches
        if not home_team or not away_team or home_odds <= 1 or away_odds <= 1:
            continue

        home_prob = odds_to_probability(home_odds)
        away_prob = odds_to_probability(away_odds)

        # Home team: their home win prob indicates attack strength
        team_data[home_team]["home_win_probs"].append(home_prob)
        # Home team: opponent's away win prob indicates home defense weakness
        team_data[home_team]["concede_probs"].append(away_prob)

        # Away team: their away win prob indicates away attack
        team_data[away_team]["away_win_probs"].append(away_prob)
        # Away team: opponent's home win prob indicates away defense weakness
        team_data[away_team]["concede_probs"].append(home_prob)

    # Calculate ratings
    ratings: dict[str, dict[str, float]] = {}

    for team, data in team_data.items():
        # Attack: average of home and away win probabilities, normalized
        home_attack = (
            sum(data["home_win_probs"]) / len(data["home_win_probs"])
            if data["home_win_probs"]
            else 0.33
        )
        away_attack = (
            sum(data["away_win_probs"]) / len(data["away_win_probs"])
            if data["away_win_probs"]
            else 0.33
        )

        # Combined attack (home contributes more due to home advantage)
        attack_prob = home_attack * 0.6 + away_attack * 0.4

        # Defense: inverse of concede probability (lower concede = better defense)
        concede_prob = (
            sum(data["concede_probs"]) / len(data["concede_probs"])
            if data["concede_probs"]
            else 0.33
        )

        # Convert probabilities to ratings (1.0 = average)
        # Attack: higher win prob = higher attack rating
        # Scale: 0.2 prob -> 0.6 rating, 0.5 prob -> 1.5 rating
        attack_rating = 0.6 + (attack_prob * 1.8)

        # Defense: lower concede prob = lower defense rating (good)
        # Scale: 0.2 concede -> 0.7 rating (good), 0.5 concede -> 1.3 rating (bad)
        defense_rating = 0.5 + (concede_prob * 1.6)

        # Clamp to reasonable bounds
        attack_rating = max(0.5, min(2.0, attack_rating))
        defense_rating = max(0.5, min(2.0, defense_rating))

        ratings[team] = {
            "attack": round(attack_rating, 3),
            "defense": round(defense_rating, 3),
        }

        matches_count = len(data["home_win_probs"]) + len(data["away_win_probs"])
        logger.debug(
            f"{team}: attack={attack_rating:.2f}, defense={defense_rating:.2f} "
            f"(from {matches_count} matches)"
        )

    logger.info(f"Calculated ratings for {len(ratings)} teams")
    return ratings


def save_team_ratings(ratings: dict[str, dict[str, float]]) -> None:
    """Save team ratings to JSON file."""
    RATINGS_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(RATINGS_FILE, "w") as f:
        json.dump(ratings, f, indent=2, sort_keys=True)

    logger.info(f"Saved ratings for {len(ratings)} teams to {RATINGS_FILE}")


async def update_team_ratings_from_history() -> int:
    """
    Main function: Calculate and save team ratings from historical data.

    Returns:
        Number of teams with updated ratings
    """
    ratings = await calculate_team_ratings_from_history()

    if ratings:
        save_team_ratings(ratings)
        return len(ratings)

    logger.warning("No ratings calculated - historical data may be empty")
    return 0
