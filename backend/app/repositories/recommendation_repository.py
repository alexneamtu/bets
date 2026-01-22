"""Repository for managing betting recommendations."""

import json
import logging
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Recommendation

logger = logging.getLogger(__name__)


async def save_recommendation(
    session: AsyncSession,
    recommendation_data: dict[str, Any],
) -> Recommendation:
    """Save a new recommendation to the database."""
    # Convert key_factors list to JSON string
    key_factors = recommendation_data.get("key_factors", [])
    if isinstance(key_factors, list):
        key_factors = json.dumps(key_factors)

    rec = Recommendation(
        date=recommendation_data["date"],
        home_team=recommendation_data["home_team"],
        away_team=recommendation_data["away_team"],
        league=recommendation_data["league"],
        kickoff=recommendation_data["kickoff"],
        best_bet=recommendation_data["best_bet"],
        odds=recommendation_data["odds"],
        edge_percent=recommendation_data["edge_percent"],
        model_probability=recommendation_data["model_probability"],
        implied_probability=recommendation_data["implied_probability"],
        stake_ron=recommendation_data["stake_ron"],
        news_summary=recommendation_data.get("news_summary"),
        key_factors=key_factors,
    )
    session.add(rec)
    await session.commit()
    await session.refresh(rec)
    return rec


async def get_recommendations_for_date(
    session: AsyncSession,
    target_date: date,
) -> list[Recommendation]:
    """Get all recommendations for a specific date."""
    stmt = (
        select(Recommendation)
        .where(
            Recommendation.date >= datetime.combine(target_date, datetime.min.time()),
            Recommendation.date < datetime.combine(target_date, datetime.max.time()),
        )
        .order_by(Recommendation.edge_percent.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_pending_results(session: AsyncSession) -> list[Recommendation]:
    """Get recommendations where outcome is not yet set and kickoff has passed."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # Use naive datetime to match DB column
    stmt = select(Recommendation).where(
        Recommendation.outcome.is_(None),
        Recommendation.kickoff < now,
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_recommendation_result(
    session: AsyncSession,
    rec_id: int,
    home_score: int,
    away_score: int,
    outcome: str,
    profit_ron: float,
) -> None:
    """Update recommendation with match result."""
    stmt = select(Recommendation).where(Recommendation.id == rec_id)
    result = await session.execute(stmt)
    rec = result.scalar_one_or_none()
    if rec:
        rec.home_score = home_score
        rec.away_score = away_score
        rec.outcome = outcome
        rec.profit_ron = profit_ron
        rec.result_checked_at = datetime.now(timezone.utc)
        await session.commit()


async def get_recommendations(
    session: AsyncSession,
    status_filter: Optional[str] = None,
    limit: int = 50,
) -> list[Recommendation]:
    """Get recommendations with optional status filter.

    Args:
        session: Database session
        status_filter: Filter by status:
            - "upcoming": kickoff not yet passed
            - "completed": kickoff has passed (any result status)
            - "pending": kickoff passed but no result yet
            - "settled": has result (won/lost/void)
            - None: all recommendations
        limit: Maximum number of results
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    stmt = select(Recommendation)

    if status_filter == "upcoming":
        # Kickoff hasn't happened yet
        stmt = stmt.where(Recommendation.kickoff >= now)
    elif status_filter == "completed":
        # Kickoff has passed (regardless of result status)
        stmt = stmt.where(Recommendation.kickoff < now)
    elif status_filter == "pending":
        # Kickoff passed but no result yet
        stmt = stmt.where(
            Recommendation.outcome.is_(None),
            Recommendation.kickoff < now,
        )
    elif status_filter == "settled":
        # Has a result (won, lost, or void)
        stmt = stmt.where(Recommendation.outcome.isnot(None))

    stmt = stmt.order_by(Recommendation.kickoff.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_result_by_teams(
    session: AsyncSession,
    home_team: str,
    away_team: str,
) -> Optional[dict[str, Any]]:
    """Look up stored result for a match by team names."""
    stmt = (
        select(Recommendation)
        .where(
            Recommendation.home_team == home_team,
            Recommendation.away_team == away_team,
            Recommendation.home_score.isnot(None),
            Recommendation.away_score.isnot(None),
        )
        .order_by(Recommendation.kickoff.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    rec = result.scalar_one_or_none()
    if rec:
        return {
            "home_score": rec.home_score,
            "away_score": rec.away_score,
            "status": "FINISHED",
        }
    return None


async def get_results_by_teams_batch(
    session: AsyncSession,
    team_pairs: list[tuple[str, str]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Batch lookup of stored results for multiple matches by team names.

    This avoids N+1 query issues by fetching all results in a single query.
    """
    from sqlalchemy import and_, or_

    if not team_pairs:
        return {}

    # Build OR conditions for all team pairs
    conditions = [
        and_(
            Recommendation.home_team == home,
            Recommendation.away_team == away,
            Recommendation.home_score.isnot(None),
            Recommendation.away_score.isnot(None),
        )
        for home, away in team_pairs
    ]

    stmt = select(Recommendation).where(or_(*conditions)).order_by(Recommendation.kickoff.desc())
    result = await session.execute(stmt)
    recs = result.scalars().all()

    # Build result dict, keeping only most recent result per team pair
    results: dict[tuple[str, str], dict[str, Any]] = {}
    for rec in recs:
        key = (rec.home_team, rec.away_team)
        if key not in results:  # Keep only first (most recent due to ORDER BY)
            results[key] = {
                "home_score": rec.home_score,
                "away_score": rec.away_score,
                "status": "FINISHED",
            }

    return results


async def get_profit_summary(
    session: AsyncSession,
    start_date: Optional[date] = None,
) -> dict[str, Any]:
    """Get profit/loss summary."""
    stmt = select(Recommendation).where(Recommendation.outcome.isnot(None))
    if start_date:
        stmt = stmt.where(Recommendation.date >= datetime.combine(start_date, datetime.min.time()))
    result = await session.execute(stmt)
    recs = list(result.scalars().all())

    total_profit = sum(r.profit_ron or 0 for r in recs)
    won = sum(1 for r in recs if r.outcome == "won")
    lost = sum(1 for r in recs if r.outcome == "lost")

    return {
        "total_profit_ron": total_profit,
        "won": won,
        "lost": lost,
        "total": len(recs),
        "win_rate": won / len(recs) if recs else 0,
    }
