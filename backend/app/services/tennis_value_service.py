"""Tennis value betting service - finds value bets in tennis matches."""

import logging
from typing import Any

from app.config import settings
from app.models.match import TennisValueBetResponse

logger = logging.getLogger(__name__)

# Tennis-specific settings
TENNIS_MIN_EDGE = 5.0  # Minimum edge percentage for tennis
TENNIS_BUDGET_FRACTION = 0.3  # Use 30% of daily budget for tennis


def calculate_tennis_probabilities(player1_odds: float, player2_odds: float) -> tuple[float, float]:
    """
    Calculate fair probabilities for tennis match.

    For tennis, we use implied probabilities with margin removal.
    Tennis typically has ~5-6% bookmaker margin.
    """
    # Calculate implied probabilities
    implied_p1 = 1 / player1_odds
    implied_p2 = 1 / player2_odds

    # Total overround (bookmaker margin)
    total = implied_p1 + implied_p2

    # Remove margin to get fair probabilities
    fair_p1 = implied_p1 / total
    fair_p2 = implied_p2 / total

    return fair_p1, fair_p2


def find_tennis_value_bets(
    matches: list[dict[str, Any]],
    min_edge: float = TENNIS_MIN_EDGE,
    budget_ron: float | None = None,
) -> list[TennisValueBetResponse]:
    """
    Find value bets in tennis matches.

    Tennis value betting strategy:
    - Use implied probabilities with margin removal
    - Look for odds that are higher than fair value
    - Focus on matches where one player is slightly undervalued
    """
    if budget_ron is None:
        budget_ron = settings.daily_budget_ron * TENNIS_BUDGET_FRACTION

    value_bets: list[TennisValueBetResponse] = []

    for i, match in enumerate(matches):
        try:
            player1 = match.get("player1", "")
            player2 = match.get("player2", "")
            player1_odds = float(match.get("player1_odds", 0))
            player2_odds = float(match.get("player2_odds", 0))
            tournament = match.get("tournament", "Unknown")
            kickoff = match.get("kickoff", "")

            if not player1 or not player2 or player1_odds <= 1.0 or player2_odds <= 1.0:
                continue

            # Calculate fair probabilities
            fair_p1, fair_p2 = calculate_tennis_probabilities(player1_odds, player2_odds)

            # Calculate implied probabilities from odds
            implied_p1 = 1 / player1_odds
            implied_p2 = 1 / player2_odds

            # Calculate edges
            edge_p1 = ((fair_p1 - implied_p1) / implied_p1) * 100
            edge_p2 = ((fair_p2 - implied_p2) / implied_p2) * 100

            # Find best value
            if edge_p1 > edge_p2 and edge_p1 >= min_edge:
                best_bet = "Player 1"
                best_odds = player1_odds
                best_edge = edge_p1
                model_prob = fair_p1
                implied_prob = implied_p1
            elif edge_p2 >= min_edge:
                best_bet = "Player 2"
                best_odds = player2_odds
                best_edge = edge_p2
                model_prob = fair_p2
                implied_prob = implied_p2
            else:
                continue

            # Calculate stake using Kelly criterion (quarter Kelly for safety)
            kelly_fraction = (model_prob * best_odds - 1) / (best_odds - 1)
            stake = max(5, min(budget_ron * 0.25, budget_ron * kelly_fraction * 0.25))
            potential_win = stake * best_odds

            value_bet = TennisValueBetResponse(
                match_id=i + 1000,  # Offset to avoid collision with football IDs
                player1=player1,
                player2=player2,
                tournament=tournament,
                kickoff=kickoff,
                player1_odds=player1_odds,
                player2_odds=player2_odds,
                best_bet=best_bet,
                odds=best_odds,
                edge_percent=best_edge,
                model_probability=model_prob,
                implied_probability=implied_prob,
                stake_ron=round(stake, 2),
                potential_win_ron=round(potential_win, 2),
            )

            value_bets.append(value_bet)

        except (ValueError, TypeError, KeyError) as e:
            logger.debug(f"Skipping invalid tennis match: {e}")
            continue

    # Sort by edge percentage descending
    value_bets.sort(key=lambda x: x.edge_percent, reverse=True)

    logger.info(f"Found {len(value_bets)} tennis value bets from {len(matches)} matches")
    return value_bets
