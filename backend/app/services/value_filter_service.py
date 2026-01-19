"""Service for filtering matches by betting value using Dixon-Coles model."""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from app.adapters.dixon_coles_adapter import predict_match_dixon_coles
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ValueBet:
    """A match with calculated betting value."""

    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff: datetime
    home_odds: float
    draw_odds: float
    away_odds: float
    best_bet: str  # "Home", "Draw", "Away"
    odds: float  # Odds for best bet
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    news_summary: Optional[str] = None
    key_factors: Optional[list[str]] = None


def calculate_implied_probability(odds: float) -> float:
    """Calculate implied probability from decimal odds."""
    return 1.0 / odds


def calculate_edge(model_prob: float, implied_prob: float) -> float:
    """Calculate edge (model probability - implied probability)."""
    return model_prob - implied_prob


def find_value_bets(
    matches: list[dict[str, Any]],
    min_edge: Optional[float] = None,
    max_bets: Optional[int] = None,
    daily_budget: Optional[float] = None,
) -> list[ValueBet]:
    """
    Filter matches for value bets using Dixon-Coles model.

    Args:
        matches: List of match dicts with odds
        min_edge: Minimum edge threshold (default from config)
        max_bets: Maximum number of bets to return (default from config)
        daily_budget: Total daily budget in RON (default from config)

    Returns:
        List of ValueBet objects sorted by edge descending
    """
    min_edge = min_edge if min_edge is not None else settings.min_edge_threshold
    max_bets = max_bets if max_bets is not None else settings.max_value_bets
    daily_budget = daily_budget if daily_budget is not None else settings.daily_budget_ron

    value_bets = []

    for idx, match in enumerate(matches):
        home_team = match.get("home_team", "")
        away_team = match.get("away_team", "")
        home_odds = match.get("home_win_odds", 0)
        draw_odds = match.get("draw_odds", 0)
        away_odds = match.get("away_win_odds", 0)

        if not all([home_team, away_team, home_odds, draw_odds, away_odds]):
            continue

        try:
            # Get Dixon-Coles predictions
            prediction = predict_match_dixon_coles(home_team, away_team)

            if "error" in prediction:
                logger.debug(f"Skipping {home_team} vs {away_team}: {prediction['error']}")
                continue

            probs = prediction.get("probabilities", {})
            home_prob = probs.get("home_win", 0)
            draw_prob = probs.get("draw", 0)
            away_prob = probs.get("away_win", 0)

            # Calculate edges for each outcome
            home_implied = calculate_implied_probability(home_odds)
            draw_implied = calculate_implied_probability(draw_odds)
            away_implied = calculate_implied_probability(away_odds)

            home_edge = calculate_edge(home_prob, home_implied)
            draw_edge = calculate_edge(draw_prob, draw_implied)
            away_edge = calculate_edge(away_prob, away_implied)

            # Find best edge
            edges = [
                ("Home", home_odds, home_edge, home_prob, home_implied),
                ("Draw", draw_odds, draw_edge, draw_prob, draw_implied),
                ("Away", away_odds, away_edge, away_prob, away_implied),
            ]
            best = max(edges, key=lambda x: x[2])
            best_bet, odds, edge, model_prob, implied_prob = best

            # Skip if edge below threshold
            if edge < min_edge:
                continue

            # Parse kickoff
            kickoff_str = match.get("kickoff", "")
            try:
                kickoff = (
                    datetime.fromisoformat(kickoff_str) if kickoff_str else datetime.now()
                )
            except (ValueError, TypeError):
                kickoff = datetime.now()

            value_bets.append(
                ValueBet(
                    match_id=match.get("match_id", idx + 1),
                    home_team=home_team,
                    away_team=away_team,
                    league=match.get("league", "Unknown"),
                    kickoff=kickoff,
                    home_odds=home_odds,
                    draw_odds=draw_odds,
                    away_odds=away_odds,
                    best_bet=best_bet,
                    odds=odds,
                    edge_percent=round(edge * 100, 2),
                    model_probability=round(model_prob, 4),
                    implied_probability=round(implied_prob, 4),
                    stake_ron=0,  # Will be calculated after filtering
                )
            )

        except Exception as e:
            logger.warning(f"Error analyzing {home_team} vs {away_team}: {e}")
            continue

    # Sort by edge descending and take top N
    value_bets.sort(key=lambda x: x.edge_percent, reverse=True)
    top_bets = value_bets[:max_bets]

    # Calculate stakes (equal split of daily budget)
    if top_bets:
        stake_per_bet = round(daily_budget / len(top_bets), 2)
        for bet in top_bets:
            bet.stake_ron = stake_per_bet

    logger.info(f"Found {len(top_bets)} value bets from {len(matches)} matches")
    return top_bets


def calculate_potential_win(stake: float, odds: float) -> float:
    """Calculate potential win from stake and odds."""
    return round(stake * odds, 2)


def calculate_profit(stake: float, odds: float, won: bool) -> float:
    """Calculate profit/loss from a bet."""
    if won:
        return round(stake * (odds - 1), 2)
    return -stake
