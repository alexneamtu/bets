"""Service for dynamically updating team ratings based on match results."""

import logging

logger = logging.getLogger(__name__)

# Learning rate for rating updates (lower = more stable)
LEARNING_RATE = 0.1
MIN_RATING = 0.3
MAX_RATING = 3.0


def calculate_rating_update(
    home_score: int,
    away_score: int,
    home_attack: float,
    home_defense: float,
    away_attack: float,
    away_defense: float,
    expected_home: float,
    expected_away: float,
) -> tuple[float, float, float, float]:
    """
    Calculate updated ratings based on match result vs expectation.

    Uses a simplified ELO-like approach:
    - If team scores more than expected: boost attack rating
    - If team concedes less than expected: boost defense rating (lower = better)

    Args:
        home_score: Actual home goals
        away_score: Actual away goals
        home_attack: Current home attack rating
        home_defense: Current home defense rating
        away_attack: Current away attack rating
        away_defense: Current away defense rating
        expected_home: Expected home goals from model
        expected_away: Expected away goals from model

    Returns:
        Tuple of (new_home_attack, new_home_defense, new_away_attack, new_away_defense)
    """
    # Calculate surprises (actual - expected)
    home_attack_surprise = home_score - expected_home
    away_attack_surprise = away_score - expected_away

    # Update attack ratings (positive surprise = boost)
    new_home_attack = home_attack + LEARNING_RATE * home_attack_surprise * 0.1
    new_away_attack = away_attack + LEARNING_RATE * away_attack_surprise * 0.1

    # Update defense ratings (conceding less = better defense = lower rating)
    # If away scored less than expected, home defense improved (goes down)
    new_home_defense = home_defense - LEARNING_RATE * (expected_away - away_score) * 0.1
    new_away_defense = away_defense - LEARNING_RATE * (expected_home - home_score) * 0.1

    # Clamp to bounds
    new_home_attack = max(MIN_RATING, min(MAX_RATING, new_home_attack))
    new_home_defense = max(MIN_RATING, min(MAX_RATING, new_home_defense))
    new_away_attack = max(MIN_RATING, min(MAX_RATING, new_away_attack))
    new_away_defense = max(MIN_RATING, min(MAX_RATING, new_away_defense))

    logger.debug(
        f"Rating update: home_attack {home_attack:.3f}->{new_home_attack:.3f}, "
        f"away_attack {away_attack:.3f}->{new_away_attack:.3f}"
    )

    return new_home_attack, new_home_defense, new_away_attack, new_away_defense
