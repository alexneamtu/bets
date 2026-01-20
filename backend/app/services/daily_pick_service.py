"""Service for generating and managing daily ticket picks."""

import json
from typing import Any

from app.db.models import DailyPick


def generate_daily_picks(
    value_bets: list[dict[str, Any]],
    max_legs: int = 3,
    stake: float = 10.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Generate Best Bet and Alternative tickets from value bets.

    Best Bet: Highest combined edge, up to max_legs selections
    Alternative: Safer option with fewer legs or higher confidence
    """
    if not value_bets:
        return _empty_ticket(stake), _empty_ticket(stake)

    # Sort by edge percentage descending
    sorted_bets = sorted(value_bets, key=lambda x: x.get("edge_percent", 0), reverse=True)

    # Best Bet: Top N by edge
    best_bet_selections = []
    for bet in sorted_bets[:max_legs]:
        best_bet_selections.append(
            {
                "home_team": bet.get("home_team") or bet.get("player1"),
                "away_team": bet.get("away_team") or bet.get("player2"),
                "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                "odds": bet.get("odds", 1.0),
                "edge_percent": bet.get("edge_percent", 0),
                "match_id": bet.get("match_id"),
            }
        )

    best_bet_odds = _calculate_combined_odds(best_bet_selections)
    best_bet_confidence = _calculate_confidence(best_bet_selections, value_bets)

    # Alternative: Top 2 with highest model probability (safer)
    by_probability = sorted(value_bets, key=lambda x: x.get("model_probability", 0), reverse=True)

    alt_selections = []
    for bet in by_probability[:2]:
        alt_selections.append(
            {
                "home_team": bet.get("home_team") or bet.get("player1"),
                "away_team": bet.get("away_team") or bet.get("player2"),
                "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                "odds": bet.get("odds", 1.0),
                "edge_percent": bet.get("edge_percent", 0),
                "match_id": bet.get("match_id"),
            }
        )

    alt_odds = _calculate_combined_odds(alt_selections)
    alt_confidence = _calculate_confidence(alt_selections, value_bets)

    best_bet = {
        "selections": best_bet_selections,
        "combined_odds": round(best_bet_odds, 2),
        "stake": stake,
        "potential_win": round(stake * best_bet_odds, 2),
        "confidence": round(best_bet_confidence, 2),
    }

    alternative = {
        "selections": alt_selections,
        "combined_odds": round(alt_odds, 2),
        "stake": stake,
        "potential_win": round(stake * alt_odds, 2),
        "confidence": round(alt_confidence, 2),
    }

    return best_bet, alternative


def calculate_ticket_result(
    selections: list[dict[str, Any]],
    match_results: dict[tuple[str, str], dict[str, int]],
) -> tuple[str, int]:
    """
    Calculate ticket result based on match outcomes.

    Returns: (result_status, legs_won)
    - result_status: "won", "lost", "pending", "partial"
    """
    if not selections:
        return "pending", 0

    legs_won = 0
    legs_pending = 0

    for sel in selections:
        home = sel.get("home_team", "")
        away = sel.get("away_team", "")
        bet_code = sel.get("bet_code", "")

        result = match_results.get((home, away))
        if not result:
            legs_pending += 1
            continue

        home_score = result.get("home_score", 0)
        away_score = result.get("away_score", 0)

        # Determine if bet won
        bet_won = False
        if bet_code == "1" and home_score > away_score:
            bet_won = True
        elif bet_code == "X" and home_score == away_score:
            bet_won = True
        elif bet_code == "2" and away_score > home_score:
            bet_won = True

        if bet_won:
            legs_won += 1

    total_legs = len(selections)
    legs_lost = total_legs - legs_won - legs_pending

    if legs_pending > 0:
        return "pending", legs_won
    elif legs_lost > 0:
        return "lost", legs_won
    else:
        return "won", legs_won


def calculate_pnl(
    result: str,
    stake: float,
    combined_odds: float,
) -> float:
    """Calculate profit/loss for a ticket."""
    if result == "won":
        return round(stake * (combined_odds - 1), 2)
    elif result == "lost":
        return -stake
    else:
        return 0.0


def format_daily_pick_for_api(pick: DailyPick) -> dict[str, Any]:
    """Format DailyPick model for API response."""
    return {
        "date": pick.date.isoformat(),
        "best_bet": {
            "selections": json.loads(pick.best_bet_selections),
            "combined_odds": pick.best_bet_odds,
            "stake": pick.best_bet_stake,
            "potential_win": round(pick.best_bet_stake * pick.best_bet_odds, 2),
            "confidence": pick.best_bet_confidence,
            "result": pick.best_bet_result,
            "pnl": pick.best_bet_pnl,
        },
        "alternative": {
            "selections": json.loads(pick.alt_selections),
            "combined_odds": pick.alt_odds,
            "stake": pick.alt_stake,
            "potential_win": round(pick.alt_stake * pick.alt_odds, 2),
            "confidence": pick.alt_confidence,
            "result": pick.alt_result,
            "pnl": pick.alt_pnl,
        },
    }


def _normalize_bet_code(bet: str) -> str:
    """Normalize bet code to 1/X/2 format."""
    bet_lower = bet.lower()
    if bet_lower in ("home", "1", "player 1"):
        return "1"
    elif bet_lower in ("draw", "x"):
        return "X"
    elif bet_lower in ("away", "2", "player 2"):
        return "2"
    return bet


def _calculate_combined_odds(selections: list[dict[str, Any]]) -> float:
    """Calculate combined odds for accumulator."""
    if not selections:
        return 1.0
    odds = 1.0
    for sel in selections:
        odds *= sel.get("odds", 1.0)
    return odds


def _calculate_confidence(
    selections: list[dict[str, Any]], all_bets: list[dict[str, Any]]
) -> float:
    """Calculate confidence based on model probabilities."""
    if not selections:
        return 0.0

    # Create lookup by match_id
    prob_lookup = {b.get("match_id"): b.get("model_probability", 0.5) for b in all_bets}

    # Combined probability
    combined = 1.0
    for sel in selections:
        prob = prob_lookup.get(sel.get("match_id"), 0.5)
        combined *= prob

    return combined


def _empty_ticket(stake: float) -> dict[str, Any]:
    """Return empty ticket structure."""
    return {
        "selections": [],
        "combined_odds": 1.0,
        "stake": stake,
        "potential_win": stake,
        "confidence": 0.0,
    }
