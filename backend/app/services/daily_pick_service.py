"""Service for generating and managing daily ticket picks."""

import json
from typing import Any

from app.constants import (
    DEFAULT_TICKET_STAKE_RON,
    FALLBACK_MAX_ODDS,
    FALLBACK_MIN_PROBABILITY,
    KELLY_FRACTION,
    MAX_ACCUMULATOR_LEG_ODDS,
    MAX_ACCUMULATOR_LEGS,
    MAX_STAKE_PERCENT,
    MIN_ACCUMULATOR_PROBABILITY,
    MIN_COMBINED_ODDS_TARGET,
    MIN_LEG_ODDS,
    MIN_TICKET_COMBINED_ODDS,
)
from app.db.models import DailyPick


def calculate_kelly_stake(
    probability: float,
    odds: float,
    bankroll: float,
    kelly_fraction: float = KELLY_FRACTION,
    max_stake_percent: float = MAX_STAKE_PERCENT,
) -> float:
    """
    Calculate optimal stake using Kelly Criterion.

    Kelly formula: f* = (bp - q) / b
    where:
        b = odds - 1 (net odds)
        p = probability of winning
        q = 1 - p (probability of losing)

    Args:
        probability: Model's estimated probability of winning
        odds: Decimal odds offered
        bankroll: Current bankroll
        kelly_fraction: Fraction of Kelly to use (0.25 = quarter Kelly)
        max_stake_percent: Maximum stake as percentage of bankroll

    Returns:
        Recommended stake amount (rounded to 2 decimals)
    """
    # Validate inputs
    if probability <= 0 or probability >= 1 or odds <= 1:
        return 0.0

    b = odds - 1  # Net odds (profit per unit staked)
    p = probability
    q = 1 - p

    # Kelly fraction: f* = (bp - q) / b
    kelly_f = (b * p - q) / b

    # If negative EV (kelly_f <= 0), don't bet
    if kelly_f <= 0:
        return 0.0

    # Apply fractional Kelly
    stake_fraction = kelly_f * kelly_fraction

    # Apply maximum stake cap
    stake_fraction = min(stake_fraction, max_stake_percent)

    # Calculate actual stake
    stake = bankroll * stake_fraction

    return round(stake, 2)


def generate_daily_picks(
    value_bets: list[dict[str, Any]],
    max_legs: int = MAX_ACCUMULATOR_LEGS,
    stake: float = DEFAULT_TICKET_STAKE_RON,
    min_combined_odds: float = MIN_COMBINED_ODDS_TARGET,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Generate Best Bet and Alternative tickets from value bets.

    Best Bet: High-confidence accumulator prioritizing probability over edge
    - Filters for bets with model_probability >= 45%
    - Caps individual leg odds at 2.5
    - Prefers bets where tipsters agree
    - Uses balanced scoring: probability weighted more than edge

    Alternative: 2/5 System (win if any 2 of top 5 hit)

    Args:
        value_bets: List of value bets sorted by edge
        max_legs: Maximum legs in accumulator (default 4)
        stake: Stake amount per ticket
        min_combined_odds: Target minimum combined odds for best bet (default 5.0)
    """
    if not value_bets:
        return _empty_ticket(stake, "accumulator"), _empty_ticket(stake, "system")

    # Pre-filter: remove bets with odds below minimum threshold (heavy favorites)
    # These don't add meaningful value even with positive edge
    value_bets = [b for b in value_bets if b.get("odds", 1.0) >= MIN_LEG_ODDS]

    if not value_bets:
        return _empty_ticket(stake, "accumulator"), _empty_ticket(stake, "system")

    # Filter for accumulatable bets: high probability, reasonable odds
    min_probability = MIN_ACCUMULATOR_PROBABILITY
    max_leg_odds = MAX_ACCUMULATOR_LEG_ODDS

    accumulatable_bets = []
    for bet in value_bets:
        prob = bet.get("model_probability", 0)
        odds = bet.get("odds", 1.0)
        consensus = bet.get("tipster_consensus")

        # Skip low probability or high odds bets
        if prob < min_probability or odds > max_leg_odds:
            continue

        # Skip bets where tipsters strongly disagree
        if consensus == "disagrees":
            continue

        # Calculate balanced score with absolute value weighting
        # Probability is important for accumulator success
        # Edge shows model confidence
        # Absolute value (edge * odds) shows real profit potential
        edge = bet.get("edge_percent", 0)
        absolute_value = (edge / 100) * odds  # e.g., 5% edge @ 2.0 odds = 0.10

        # Score = 40% probability + 30% edge + 30% absolute value
        # This penalizes heavy favorites where even good edge has little value
        balanced_score = (prob * 100 * 0.4) + (edge * 0.3) + (absolute_value * 100 * 0.3)

        # Bonus for tipster agreement
        if consensus == "agrees":
            balanced_score += 5

        accumulatable_bets.append({**bet, "_balanced_score": balanced_score})

    # Sort by balanced score (probability-weighted)
    accumulatable_bets.sort(key=lambda x: x.get("_balanced_score", 0), reverse=True)

    # Build accumulator from highest scoring bets
    best_bet_selections = []
    current_odds = 1.0

    for bet in accumulatable_bets[:max_legs]:
        selection = {
            "home_team": bet.get("home_team") or bet.get("player1"),
            "away_team": bet.get("away_team") or bet.get("player2"),
            "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
            "odds": bet.get("odds", 1.0),
            "edge_percent": bet.get("edge_percent", 0),
            "match_id": bet.get("match_id"),
            "kickoff": bet.get("kickoff"),
            "sport": bet.get("sport"),
            "key_factors": bet.get("key_factors", []),
            "model_probability": bet.get("model_probability", 0.5),
        }
        best_bet_selections.append(selection)
        current_odds *= bet.get("odds", 1.0)

        # Stop adding if we've reached target odds and have at least 2 legs
        if current_odds >= min_combined_odds and len(best_bet_selections) >= 2:
            break

    # Fallback: if no high-probability bets, use top 2 by edge with lower thresholds
    if len(best_bet_selections) < 2:
        fallback_bets = [
            b
            for b in value_bets
            if b.get("model_probability", 0) >= FALLBACK_MIN_PROBABILITY
            and b.get("odds", 1.0) <= FALLBACK_MAX_ODDS
        ]
        fallback_bets.sort(key=lambda x: x.get("edge_percent", 0), reverse=True)

        for bet in fallback_bets[:2]:
            if bet.get("match_id") not in [s.get("match_id") for s in best_bet_selections]:
                selection = {
                    "home_team": bet.get("home_team") or bet.get("player1"),
                    "away_team": bet.get("away_team") or bet.get("player2"),
                    "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                    "odds": bet.get("odds", 1.0),
                    "edge_percent": bet.get("edge_percent", 0),
                    "match_id": bet.get("match_id"),
                    "kickoff": bet.get("kickoff"),
                    "sport": bet.get("sport"),
                    "key_factors": bet.get("key_factors", []),
                    "model_probability": bet.get("model_probability", 0.5),
                }
                best_bet_selections.append(selection)
                if len(best_bet_selections) >= 2:
                    break

    # Ensure minimum combined odds threshold
    # If combined odds are too low, try adding more legs
    current_combined = _calculate_combined_odds(best_bet_selections)
    if current_combined < MIN_TICKET_COMBINED_ODDS and len(best_bet_selections) < max_legs:
        # Get remaining bets not already in selections
        selected_match_ids = {s.get("match_id") for s in best_bet_selections}
        remaining_bets = [
            b for b in accumulatable_bets if b.get("match_id") not in selected_match_ids
        ]

        for bet in remaining_bets:
            if len(best_bet_selections) >= max_legs:
                break
            selection = {
                "home_team": bet.get("home_team") or bet.get("player1"),
                "away_team": bet.get("away_team") or bet.get("player2"),
                "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                "odds": bet.get("odds", 1.0),
                "edge_percent": bet.get("edge_percent", 0),
                "match_id": bet.get("match_id"),
                "kickoff": bet.get("kickoff"),
                "sport": bet.get("sport"),
                "key_factors": bet.get("key_factors", []),
                "model_probability": bet.get("model_probability", 0.5),
            }
            best_bet_selections.append(selection)
            current_combined = _calculate_combined_odds(best_bet_selections)
            if current_combined >= MIN_TICKET_COMBINED_ODDS:
                break

    best_bet_odds = _calculate_combined_odds(best_bet_selections)
    best_bet_confidence = _calculate_confidence(best_bet_selections, value_bets)

    # Calculate combined probability for display
    combined_prob = 1.0
    for sel in best_bet_selections:
        combined_prob *= sel.get("model_probability", 0.5)

    best_bet = {
        "ticket_type": "accumulator",
        "description": f"High Confidence {len(best_bet_selections)}-Fold",
        "selections": best_bet_selections,
        "combined_odds": round(best_bet_odds, 2),
        "stake": stake,
        "potential_win": round(stake * best_bet_odds, 2),
        "confidence": round(best_bet_confidence, 2),
        "combined_probability": round(combined_prob, 4),
        "expected_value": round(combined_prob * best_bet_odds, 2),  # Should be > 1.0
    }

    # Alternative: 2/5 System (if 5+ bets available)
    # Use original edge-sorted bets for variety
    sorted_bets = sorted(value_bets, key=lambda x: x.get("edge_percent", 0), reverse=True)

    if len(sorted_bets) >= 5:
        top5 = sorted_bets[:5]
        alt_selections = []
        for bet in top5:
            alt_selections.append(
                {
                    "home_team": bet.get("home_team") or bet.get("player1"),
                    "away_team": bet.get("away_team") or bet.get("player2"),
                    "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                    "odds": bet.get("odds", 1.0),
                    "edge_percent": bet.get("edge_percent", 0),
                    "match_id": bet.get("match_id"),
                    "kickoff": bet.get("kickoff"),
                    "sport": bet.get("sport"),
                    "key_factors": bet.get("key_factors", []),
                    "model_probability": bet.get("model_probability", 0.5),
                }
            )

        # 2/5 system = C(5,2) = 10 combinations
        num_combos = 10
        system_stake_per_combo = stake / 2  # Split stake across combos
        total_system_stake = system_stake_per_combo * num_combos

        # Estimated avg combined odds for 2-fold combos
        avg_odds = sum(b.get("odds", 1.0) for b in top5) / len(top5)
        estimated_combo_odds = avg_odds * avg_odds

        alt_confidence = _calculate_confidence(alt_selections, value_bets)

        alternative = {
            "ticket_type": "system",
            "description": "2/5 System (win if any 2 hit)",
            "selections": alt_selections,
            "combined_odds": round(estimated_combo_odds, 2),
            "stake": round(total_system_stake, 2),
            "potential_win": round(system_stake_per_combo * estimated_combo_odds * num_combos, 2),
            "confidence": round(alt_confidence, 2),
        }
    else:
        # Fallback: Top bets by probability if not enough bets for system
        by_probability = sorted(
            value_bets, key=lambda x: x.get("model_probability", 0), reverse=True
        )
        alt_selections = []
        for bet in by_probability:
            alt_selections.append(
                {
                    "home_team": bet.get("home_team") or bet.get("player1"),
                    "away_team": bet.get("away_team") or bet.get("player2"),
                    "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
                    "odds": bet.get("odds", 1.0),
                    "edge_percent": bet.get("edge_percent", 0),
                    "match_id": bet.get("match_id"),
                    "kickoff": bet.get("kickoff"),
                    "sport": bet.get("sport"),
                    "key_factors": bet.get("key_factors", []),
                    "model_probability": bet.get("model_probability", 0.5),
                }
            )
            # Stop when we have enough odds or max legs
            current_alt_odds = _calculate_combined_odds(alt_selections)
            if current_alt_odds >= MIN_TICKET_COMBINED_ODDS or len(alt_selections) >= 4:
                break

        alt_odds = _calculate_combined_odds(alt_selections)
        alt_confidence = _calculate_confidence(alt_selections, value_bets)

        description = "Safe Double" if len(alt_selections) == 2 else f"{len(alt_selections)}-Fold"
        alternative = {
            "ticket_type": "accumulator",
            "description": description,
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
    ticket_type: str = "accumulator",
) -> tuple[str, int]:
    """
    Calculate ticket result based on match outcomes.

    Args:
        selections: List of bet selections
        match_results: Dict mapping (home, away) -> {home_score, away_score}
        ticket_type: "accumulator" or "system" (2/5 system requires 2+ wins)

    Returns: (result_status, legs_won)
    - result_status: "won", "lost", "pending"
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

    # For 2/5 system bet: win if at least 2 selections hit
    # "partial" is used when some legs win but result may still be unprofitable
    if ticket_type == "system" and total_legs == 5:
        if legs_won >= 2:
            # Will be marked as "partial" or "won" based on PNL in results_checker_job
            return "won", legs_won
        else:
            return "lost", legs_won

    # For accumulator: all legs must win
    if legs_lost > 0:
        return "lost", legs_won
    else:
        return "won", legs_won


def calculate_pnl(
    result: str,
    stake: float,
    combined_odds: float,
    ticket_type: str = "accumulator",
    legs_won: int = 0,
    selections: list[dict[str, Any]] | None = None,
) -> float:
    """Calculate profit/loss for a ticket.

    For system bets (2/5), calculates payout from winning combinations.
    For accumulators, standard calculation.
    """
    if result == "pending":
        return 0.0

    if result == "lost":
        return -stake

    # For accumulator: standard calculation
    if ticket_type != "system" or not selections or len(selections) != 5:
        return round(stake * (combined_odds - 1), 2)

    # For 2/5 system: calculate actual payout from winning 2-fold combinations
    # C(5,2) = 10 combinations, stake is split across them
    stake_per_combo = stake / 10  # 10 combinations in 2/5 system

    # Get odds for each selection
    odds_list = [sel.get("odds", 1.0) for sel in selections]

    # We need to know which selections won
    # Since we don't have that info here, estimate based on legs_won
    # In a real implementation, we'd pass which specific legs won
    total_payout = 0.0

    if legs_won >= 2:
        # Calculate winning combinations
        # Number of winning 2-combos from legs_won winners = C(legs_won, 2)
        from math import comb

        winning_combos = comb(legs_won, 2)

        # Estimate average odds for winning combos
        avg_odds = sum(odds_list) / len(odds_list)
        avg_combo_odds = avg_odds * avg_odds

        total_payout = stake_per_combo * avg_combo_odds * winning_combos

    return round(total_payout - stake, 2)


def format_daily_pick_for_api(pick: DailyPick) -> dict[str, Any]:
    """Format DailyPick model for API response."""
    best_bet_selections = json.loads(pick.best_bet_selections)
    alt_selections = json.loads(pick.alt_selections)

    # Determine ticket types based on number of selections
    best_bet_type = "accumulator"
    best_bet_desc = f"Top {len(best_bet_selections)} Accumulator"

    # 5 selections = 2/5 system, otherwise accumulator
    if len(alt_selections) == 5:
        alt_type = "system"
        alt_desc = "2/5 System (win if any 2 hit)"
    else:
        alt_type = "accumulator"
        alt_desc = "Safe Double" if len(alt_selections) == 2 else "Accumulator"

    return {
        "date": pick.date.isoformat(),
        "best_bet": {
            "ticket_type": best_bet_type,
            "description": best_bet_desc,
            "selections": best_bet_selections,
            "combined_odds": pick.best_bet_odds,
            "stake": pick.best_bet_stake,
            "potential_win": round(pick.best_bet_stake * pick.best_bet_odds, 2),
            "confidence": pick.best_bet_confidence,
            "result": pick.best_bet_result,
            "pnl": pick.best_bet_pnl,
            "placed": pick.best_bet_placed,
        },
        "alternative": {
            "ticket_type": alt_type,
            "description": alt_desc,
            "selections": alt_selections,
            "combined_odds": pick.alt_odds,
            "stake": pick.alt_stake,
            "potential_win": round(pick.alt_stake * pick.alt_odds, 2),
            "confidence": pick.alt_confidence,
            "result": pick.alt_result,
            "pnl": pick.alt_pnl,
            "placed": pick.alt_placed,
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


def _empty_ticket(stake: float, ticket_type: str = "accumulator") -> dict[str, Any]:
    """Return empty ticket structure."""
    return {
        "ticket_type": ticket_type,
        "description": "No picks available",
        "selections": [],
        "combined_odds": 1.0,
        "stake": stake,
        "potential_win": stake,
        "confidence": 0.0,
    }
