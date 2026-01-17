"""
Expected Value calculator adapter
Adapted from jbram22/ev_sports_betting repository
"""
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

def decimal_to_fractional(decimal_odds: float) -> float:
    """
    Convert decimal odds to fractional odds

    Args:
        decimal_odds: Odds in decimal format (e.g., 2.50)

    Returns:
        Fractional odds (e.g., 1.50)
    """
    return decimal_odds - 1.0

def expected_value(bet_size: float, fair_win_prob: float, decimal_odds: float) -> float:
    """
    Calculate expected value of a bet

    Formula: EV = (Win Amount × Win Probability) - (Bet Size × Loss Probability)

    Args:
        bet_size: Amount to bet
        fair_win_prob: True probability of winning (from model)
        decimal_odds: Bookmaker's decimal odds

    Returns:
        Expected value in same currency as bet_size
    """
    win = (bet_size * decimal_odds) - bet_size
    ev = (win * fair_win_prob) - ((1 - fair_win_prob) * bet_size)
    return ev

def kelly_criterion(p_win: float, fractional_odds: float) -> float:
    """
    Calculate optimal bet size using Kelly Criterion

    Formula: f = p - q/b
    where f = fraction of bankroll to bet
          p = probability of winning
          q = probability of losing (1-p)
          b = fractional odds

    Args:
        p_win: Probability of winning
        fractional_odds: Fractional odds (decimal - 1)

    Returns:
        Fraction of bankroll to bet (0-1)
    """
    if fractional_odds <= 0:
        return 0.0

    fraction = p_win - (1 - p_win) / fractional_odds
    return max(0.0, fraction)

def calculate_ev_and_kelly(
    model_prob: float,
    bookmaker_odds: float,
    bankroll: float = 1000.0,
    fractional_kelly: float = 0.25
) -> Dict[str, Any]:
    """
    Calculate expected value and recommended bet size using Kelly Criterion

    Args:
        model_prob: Model's predicted probability (0-1)
        bookmaker_odds: Bookmaker's decimal odds
        bankroll: Total bankroll in currency units
        fractional_kelly: Kelly fraction to use (0.25 = quarter Kelly for safety)

    Returns:
        Dictionary containing:
        - ev: Expected value per unit bet
        - edge_percentage: Edge as percentage
        - recommended_bet: Recommended bet amount
        - recommendation: "BET" or "SKIP"
        - kelly_fraction: Full Kelly fraction
    """
    if model_prob <= 0 or model_prob >= 1:
        logger.warning(f"Invalid probability: {model_prob}")
        return {
            "ev": 0.0,
            "edge_percentage": 0.0,
            "recommended_bet": 0.0,
            "recommendation": "SKIP",
            "kelly_fraction": 0.0
        }

    ev_per_unit = expected_value(1.0, model_prob, bookmaker_odds)
    edge_percentage = ev_per_unit * 100

    fractional_odds = decimal_to_fractional(bookmaker_odds)
    kelly_fraction_full = kelly_criterion(model_prob, fractional_odds)

    if ev_per_unit > 0 and kelly_fraction_full > 0:
        kelly_bet = bankroll * kelly_fraction_full * fractional_kelly
        bet_size = round(kelly_bet, 2)
        recommendation = "BET" if edge_percentage > 5.0 else "CONSIDER"
    else:
        bet_size = 0.0
        recommendation = "SKIP"

    logger.debug(
        f"EV Calculation: prob={model_prob:.3f}, odds={bookmaker_odds:.2f}, "
        f"ev={ev_per_unit:.4f}, edge={edge_percentage:.2f}%, "
        f"kelly={kelly_fraction_full:.4f}, bet=${bet_size:.2f}"
    )

    return {
        "ev": ev_per_unit,
        "edge_percentage": edge_percentage,
        "recommended_bet": bet_size,
        "recommendation": recommendation,
        "kelly_fraction": kelly_fraction_full
    }

def remove_vig(underdog_odds: float, favorite_odds: float) -> Dict[str, float]:
    """
    Remove bookmaker's vig (overround) to get fair probabilities

    Args:
        underdog_odds: Decimal odds for underdog
        favorite_odds: Decimal odds for favorite

    Returns:
        Dictionary with fair probabilities and no-vig odds
    """
    underdog_implied = 1 / underdog_odds
    favorite_implied = 1 / favorite_odds

    total_implied = underdog_implied + favorite_implied

    fair_underdog_prob = underdog_implied / total_implied
    fair_favorite_prob = favorite_implied / total_implied

    no_vig_underdog_odds = 1 / fair_underdog_prob
    no_vig_favorite_odds = 1 / fair_favorite_prob

    return {
        "underdog_prob": fair_underdog_prob,
        "favorite_prob": fair_favorite_prob,
        "no_vig_underdog_odds": no_vig_underdog_odds,
        "no_vig_favorite_odds": no_vig_favorite_odds,
        "vig_percentage": (total_implied - 1) * 100
    }
