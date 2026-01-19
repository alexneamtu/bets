"""Tennis value betting service - finds value bets in tennis matches."""

import logging
from typing import Any

from app.config import settings
from app.models.match import TennisValueBetResponse

logger = logging.getLogger(__name__)

# Tennis-specific settings
TENNIS_MIN_EDGE = 3.0  # Lower minimum edge for tennis (tighter margins)
TENNIS_BUDGET_FRACTION = 0.3  # Use 30% of daily budget for tennis


def calculate_tennis_model_probabilities(
    player1_odds: float, player2_odds: float
) -> tuple[float, float]:
    """
    Calculate model probabilities for tennis match using favorite-longshot bias.

    Research shows tennis markets have a favorite-longshot bias: favorites are
    underbet and underdogs are overbet. We model this by:
    1. Removing bookmaker margin proportionally
    2. Applying a favorite bias correction based on odds ratio

    For lopsided matches (high odds ratio), we boost favorite probability more.
    """
    # Calculate implied probabilities
    implied_p1 = 1 / player1_odds
    implied_p2 = 1 / player2_odds
    total = implied_p1 + implied_p2

    # Remove margin proportionally
    fair_p1 = implied_p1 / total
    fair_p2 = implied_p2 / total

    # Calculate odds ratio (how lopsided the match is)
    odds_ratio = max(player1_odds, player2_odds) / min(player1_odds, player2_odds)

    # Favorite-longshot bias correction
    # For close matches (ratio ~1.0): minimal adjustment
    # For lopsided matches (ratio > 2.0): larger adjustment
    # Max adjustment of 5% probability shift toward favorite
    if odds_ratio > 1.3:
        bias_adjustment = min(0.05, (odds_ratio - 1.0) * 0.025)

        if player1_odds < player2_odds:
            # Player 1 is favorite
            model_p1 = fair_p1 + bias_adjustment
            model_p2 = 1 - model_p1
        else:
            # Player 2 is favorite
            model_p2 = fair_p2 + bias_adjustment
            model_p1 = 1 - model_p2
    else:
        # Close match - no bias adjustment
        model_p1 = fair_p1
        model_p2 = fair_p2

    return model_p1, model_p2


def find_tennis_value_bets(
    matches: list[dict[str, Any]],
    min_edge: float = TENNIS_MIN_EDGE,
    budget_ron: float | None = None,
) -> list[TennisValueBetResponse]:
    """
    Find value bets in tennis matches.

    Tennis value betting strategy:
    - Use a model that slightly favors favorites (market tends to overbetting underdogs)
    - Compare model probability vs implied probability
    - Look for matches where the bookmaker is offering better odds than our model expects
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

            # Calculate model probabilities
            model_p1, model_p2 = calculate_tennis_model_probabilities(player1_odds, player2_odds)

            # Calculate implied probabilities from odds
            implied_p1 = 1 / player1_odds
            implied_p2 = 1 / player2_odds

            # Calculate expected value for each bet
            # EV = (prob_win * odds) - 1
            # Edge = EV * 100 (as percentage)
            ev_p1 = (model_p1 * player1_odds) - 1
            ev_p2 = (model_p2 * player2_odds) - 1

            edge_p1 = ev_p1 * 100
            edge_p2 = ev_p2 * 100

            # Find best value
            if edge_p1 > edge_p2 and edge_p1 >= min_edge:
                best_bet = "Player 1"
                best_odds = player1_odds
                best_edge = edge_p1
                model_prob = model_p1
                implied_prob = implied_p1
            elif edge_p2 >= min_edge:
                best_bet = "Player 2"
                best_odds = player2_odds
                best_edge = edge_p2
                model_prob = model_p2
                implied_prob = implied_p2
            else:
                continue

            # Calculate stake using Kelly criterion (quarter Kelly for safety)
            kelly_fraction = (model_prob * best_odds - 1) / (best_odds - 1)
            kelly_fraction = max(0, kelly_fraction)  # Ensure non-negative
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

    # Limit to top 10 to match football
    value_bets = value_bets[: settings.max_value_bets]

    logger.info(f"Found {len(value_bets)} tennis value bets from {len(matches)} matches")
    return value_bets
