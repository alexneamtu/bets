"""Service for filtering matches by betting value using Dixon-Coles model.

Now integrates LLM research to improve bet selection:
- Tipster consensus adjusts model probabilities
- Negative news (injuries/suspensions) can penalize bets
- Research flags are included in bet output
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from app.adapters.dixon_coles_adapter import predict_match_dixon_coles
from app.config import settings

logger = logging.getLogger(__name__)

# Adjustment factors for research integration
TIPSTER_CONSENSUS_BOOST = 0.03  # Boost probability by 3% if tipsters agree
TIPSTER_CONSENSUS_PENALTY = 0.02  # Reduce probability by 2% if tipsters disagree
NEGATIVE_NEWS_PENALTY = 0.02  # Reduce probability by 2% per negative news item (max 2)
HIGH_CONFIDENCE_BOOST = 0.01  # Extra boost for high confidence tipster predictions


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
    # Research integration fields
    tipster_consensus: Optional[str] = None  # "agrees", "disagrees", "neutral"
    research_adjustment: float = 0.0  # Probability adjustment from research
    negative_news_count: int = 0  # Count of negative news items


@dataclass
class MatchResearchSummary:
    """Summary of research for a match, used to adjust bet selection."""

    tipster_prediction: Optional[str] = None  # "Home", "Draw", "Away", or None
    tipster_confidence: Optional[str] = None  # "high", "medium", "low"
    tipster_count: int = 0
    negative_news_home: int = 0  # Negative news affecting home team
    negative_news_away: int = 0  # Negative news affecting away team
    key_factors: list[str] = field(default_factory=list)
    news_summary: Optional[str] = None


def calculate_implied_probability(odds: float) -> float:
    """Calculate implied probability from decimal odds."""
    return 1.0 / odds


def calculate_edge(model_prob: float, implied_prob: float) -> float:
    """Calculate edge (model probability - implied probability)."""
    return model_prob - implied_prob


def extract_research_summary(research: Any, home_team: str, away_team: str) -> MatchResearchSummary:
    """
    Extract a summary from MatchResearch for bet selection.

    Args:
        research: MatchResearch object from news_sentiment_adapter
        home_team: Home team name
        away_team: Away team name

    Returns:
        MatchResearchSummary with extracted data
    """
    summary = MatchResearchSummary()

    if not research:
        return summary

    # Extract tipster consensus
    tipster_predictions = getattr(research, "tipster_predictions", []) or []
    if tipster_predictions:
        summary.tipster_count = len(tipster_predictions)

        # Count predictions by outcome
        prediction_counts: dict[str, int] = {}
        high_confidence_predictions: dict[str, int] = {}

        for tip in tipster_predictions:
            pred = getattr(tip, "prediction", "")
            confidence = getattr(tip, "confidence", "medium")

            # Normalize prediction to Home/Draw/Away
            normalized_pred = None
            if pred in ("Home Win", "Home", "1"):
                normalized_pred = "Home"
            elif pred in ("Away Win", "Away", "2"):
                normalized_pred = "Away"
            elif pred in ("Draw", "X"):
                normalized_pred = "Draw"

            if normalized_pred:
                prediction_counts[normalized_pred] = prediction_counts.get(normalized_pred, 0) + 1
                if confidence == "high":
                    high_confidence_predictions[normalized_pred] = (
                        high_confidence_predictions.get(normalized_pred, 0) + 1
                    )

        # Find majority prediction
        if prediction_counts:
            max_count = max(prediction_counts.values())
            majority_preds = [p for p, c in prediction_counts.items() if c == max_count]

            # Only set tipster prediction if there's a clear majority (>50%)
            if len(majority_preds) == 1 and max_count > len(tipster_predictions) / 2:
                summary.tipster_prediction = majority_preds[0]

                # Check confidence level
                if high_confidence_predictions.get(majority_preds[0], 0) > 0:
                    summary.tipster_confidence = "high"
                else:
                    summary.tipster_confidence = "medium"

    # Extract negative news counts
    news_items = getattr(research, "news_items", []) or []
    home_lower = home_team.lower()
    away_lower = away_team.lower()

    for item in news_items:
        sentiment = getattr(item, "sentiment", "neutral")
        category = getattr(item, "category", "general")
        headline = getattr(item, "headline", "").lower()

        if sentiment == "negative" and category in ("injury", "suspension"):
            # Check which team the news is about
            if home_lower in headline or any(word in headline for word in home_lower.split()[:2]):
                summary.negative_news_home += 1
            elif away_lower in headline or any(word in headline for word in away_lower.split()[:2]):
                summary.negative_news_away += 1

    # Extract key factors and news summary
    summary.key_factors = getattr(research, "key_factors", []) or []

    # Build news summary from negative items
    negative_headlines = [
        getattr(item, "headline", "")
        for item in news_items
        if getattr(item, "sentiment", "") == "negative"
        and getattr(item, "category", "") in ("injury", "suspension")
    ]
    if negative_headlines:
        summary.news_summary = "; ".join(negative_headlines[:2])

    return summary


def calculate_research_adjustment(
    best_bet: str,
    research: MatchResearchSummary,
) -> tuple[float, str]:
    """
    Calculate probability adjustment based on research.

    Args:
        best_bet: The predicted best bet ("Home", "Draw", "Away")
        research: Research summary for the match

    Returns:
        Tuple of (adjustment_amount, consensus_type)
    """
    adjustment = 0.0
    consensus = "neutral"

    # Tipster consensus adjustment
    if research.tipster_prediction and research.tipster_count >= 2:
        if research.tipster_prediction == best_bet:
            # Tipsters agree with our model
            adjustment += TIPSTER_CONSENSUS_BOOST
            consensus = "agrees"
            # Extra boost for high confidence
            if research.tipster_confidence == "high":
                adjustment += HIGH_CONFIDENCE_BOOST
            logger.debug(
                f"Tipsters agree with {best_bet}, boosting probability by {adjustment:.2%}"
            )
        else:
            # Tipsters disagree with our model
            adjustment -= TIPSTER_CONSENSUS_PENALTY
            consensus = "disagrees"
            logger.debug(
                f"Tipsters disagree (predict {research.tipster_prediction}), "
                f"reducing probability by {TIPSTER_CONSENSUS_PENALTY:.2%}"
            )

    # Negative news adjustment
    # Penalize bets where our predicted winner has negative news
    if best_bet == "Home" and research.negative_news_home > 0:
        penalty = min(research.negative_news_home, 2) * NEGATIVE_NEWS_PENALTY
        adjustment -= penalty
        logger.debug(
            f"Home team has {research.negative_news_home} negative news items, "
            f"reducing probability by {penalty:.2%}"
        )
    elif best_bet == "Away" and research.negative_news_away > 0:
        penalty = min(research.negative_news_away, 2) * NEGATIVE_NEWS_PENALTY
        adjustment -= penalty
        logger.debug(
            f"Away team has {research.negative_news_away} negative news items, "
            f"reducing probability by {penalty:.2%}"
        )

    # For draws, penalize if either team has significant negative news
    # (injuries often lead to fewer goals, but also less predictable outcomes)

    return adjustment, consensus


def find_value_bets(
    matches: list[dict[str, Any]],
    min_edge: Optional[float] = None,
    max_bets: Optional[int] = None,
    daily_budget: Optional[float] = None,
    research_data: Optional[dict[str, Any]] = None,
) -> list[ValueBet]:
    """
    Filter matches for value bets using Dixon-Coles model.

    Now integrates research data to adjust probabilities:
    - Tipster consensus can boost or reduce model probability
    - Negative news (injuries/suspensions) can penalize bets

    Args:
        matches: List of match dicts with odds
        min_edge: Minimum edge threshold (default from config)
        max_bets: Maximum number of bets to return (default from config)
        daily_budget: Total daily budget in RON (default from config)
        research_data: Dict mapping match_key (home_team:away_team) to MatchResearch

    Returns:
        List of ValueBet objects sorted by edge descending
    """
    min_edge = min_edge if min_edge is not None else settings.min_edge_threshold
    max_bets = max_bets if max_bets is not None else settings.max_value_bets
    daily_budget = daily_budget if daily_budget is not None else settings.daily_budget_ron
    research_data = research_data or {}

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

            # Find best edge (before research adjustment)
            edges = [
                ("Home", home_odds, home_edge, home_prob, home_implied),
                ("Draw", draw_odds, draw_edge, draw_prob, draw_implied),
                ("Away", away_odds, away_edge, away_prob, away_implied),
            ]
            best = max(edges, key=lambda x: x[2])
            best_bet, odds, edge, model_prob, implied_prob = best

            # Get research for this match and calculate adjustment
            match_key = f"{home_team}:{away_team}"
            research = research_data.get(match_key)
            research_summary = extract_research_summary(research, home_team, away_team)
            research_adjustment, consensus = calculate_research_adjustment(
                best_bet, research_summary
            )

            # Apply research adjustment to model probability and recalculate edge
            adjusted_prob = max(0.01, min(0.99, model_prob + research_adjustment))
            adjusted_edge = calculate_edge(adjusted_prob, implied_prob)

            # Log significant adjustments
            if abs(research_adjustment) > 0.01:
                logger.info(
                    f"{home_team} vs {away_team}: Research adjustment {research_adjustment:+.2%} "
                    f"(tipsters {consensus}, neg_news: home={research_summary.negative_news_home}, "
                    f"away={research_summary.negative_news_away})"
                )

            # Skip if adjusted edge below threshold
            if adjusted_edge < min_edge:
                if edge >= min_edge:
                    logger.info(
                        f"Skipping {home_team} vs {away_team}: edge dropped from "
                        f"{edge:.2%} to {adjusted_edge:.2%} after research"
                    )
                continue

            # Parse kickoff
            kickoff_str = match.get("kickoff", "")
            try:
                kickoff = (
                    datetime.fromisoformat(kickoff_str)
                    if kickoff_str
                    else datetime.now(timezone.utc)
                )
            except (ValueError, TypeError):
                kickoff = datetime.now(timezone.utc)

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
                    edge_percent=round(adjusted_edge * 100, 2),
                    model_probability=round(adjusted_prob, 4),
                    implied_probability=round(implied_prob, 4),
                    stake_ron=0,  # Will be calculated after filtering
                    key_factors=(
                        research_summary.key_factors[:2] if research_summary.key_factors else None
                    ),
                    news_summary=research_summary.news_summary,
                    tipster_consensus=consensus if consensus != "neutral" else None,
                    research_adjustment=round(research_adjustment, 4),
                    negative_news_count=research_summary.negative_news_home
                    + research_summary.negative_news_away,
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


def find_value_candidates(
    matches: list[dict[str, Any]],
    min_edge: float = 0.05,  # Lower threshold for candidates
    max_candidates: int = 30,
) -> list[dict[str, Any]]:
    """
    Quick pass to find matches that could be value bets.

    This is a fast filter to identify candidates before expensive
    research fetching. Uses a lower edge threshold than final selection.

    Args:
        matches: List of match dicts with odds
        min_edge: Minimum edge threshold for candidates (default 5%)
        max_candidates: Maximum number of candidates to return

    Returns:
        List of match dicts that are potential value bets
    """
    candidates = []

    for match in matches:
        home_team = match.get("home_team", "")
        away_team = match.get("away_team", "")
        home_odds = match.get("home_win_odds", 0)
        draw_odds = match.get("draw_odds", 0)
        away_odds = match.get("away_win_odds", 0)

        if not all([home_team, away_team, home_odds, draw_odds, away_odds]):
            continue

        try:
            prediction = predict_match_dixon_coles(home_team, away_team)

            if "error" in prediction:
                continue

            probs = prediction.get("probabilities", {})
            home_prob = probs.get("home_win", 0)
            draw_prob = probs.get("draw", 0)
            away_prob = probs.get("away_win", 0)

            # Calculate best edge
            home_edge = calculate_edge(home_prob, calculate_implied_probability(home_odds))
            draw_edge = calculate_edge(draw_prob, calculate_implied_probability(draw_odds))
            away_edge = calculate_edge(away_prob, calculate_implied_probability(away_odds))

            best_edge = max(home_edge, draw_edge, away_edge)

            if best_edge >= min_edge:
                candidates.append({**match, "_edge": best_edge})

        except Exception:
            continue

    # Sort by edge and return top candidates
    candidates.sort(key=lambda x: x.get("_edge", 0), reverse=True)
    return candidates[:max_candidates]


def calculate_potential_win(stake: float, odds: float) -> float:
    """Calculate potential win from stake and odds."""
    return round(stake * odds, 2)


def calculate_profit(stake: float, odds: float, won: bool) -> float:
    """Calculate profit/loss from a bet."""
    if won:
        return round(stake * (odds - 1), 2)
    return -stake
