"""Repository for DailyPick database operations."""

import json
from datetime import date
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DailyPick


async def save_daily_pick(
    session: AsyncSession,
    pick_date: date,
    best_bet_selections: list[dict[str, Any]],
    best_bet_odds: float,
    best_bet_confidence: float,
    alt_selections: list[dict[str, Any]],
    alt_odds: float,
    alt_confidence: float,
    best_bet_stake: float = 10.0,
    alt_stake: float = 10.0,
) -> DailyPick:
    """Save or update daily pick for a given date."""

    # Check if pick already exists for this date
    stmt = select(DailyPick).where(DailyPick.date == pick_date)
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Update existing
        existing.best_bet_selections = json.dumps(best_bet_selections)
        existing.best_bet_odds = best_bet_odds
        existing.best_bet_stake = best_bet_stake
        existing.best_bet_confidence = best_bet_confidence
        existing.alt_selections = json.dumps(alt_selections)
        existing.alt_odds = alt_odds
        existing.alt_stake = alt_stake
        existing.alt_confidence = alt_confidence
        pick = existing
    else:
        # Create new
        pick = DailyPick(
            date=pick_date,
            best_bet_selections=json.dumps(best_bet_selections),
            best_bet_odds=best_bet_odds,
            best_bet_stake=best_bet_stake,
            best_bet_confidence=best_bet_confidence,
            alt_selections=json.dumps(alt_selections),
            alt_odds=alt_odds,
            alt_stake=alt_stake,
            alt_confidence=alt_confidence,
        )
        session.add(pick)

    await session.commit()
    await session.refresh(pick)
    return pick


async def get_daily_pick_by_date(
    session: AsyncSession,
    pick_date: date,
) -> Optional[DailyPick]:
    """Get daily pick for a specific date."""
    stmt = select(DailyPick).where(DailyPick.date == pick_date)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_recent_daily_picks(
    session: AsyncSession,
    limit: int = 7,
) -> list[DailyPick]:
    """Get recent daily picks ordered by date descending."""
    stmt = select(DailyPick).order_by(desc(DailyPick.date)).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_daily_pick_results(
    session: AsyncSession,
    pick_date: date,
    best_bet_result: str,
    best_bet_pnl: float,
    alt_result: str,
    alt_pnl: float,
) -> Optional[DailyPick]:
    """Update results for a daily pick."""
    pick = await get_daily_pick_by_date(session, pick_date)
    if not pick:
        return None

    pick.best_bet_result = best_bet_result
    pick.best_bet_pnl = best_bet_pnl
    pick.alt_result = alt_result
    pick.alt_pnl = alt_pnl

    await session.commit()
    await session.refresh(pick)
    return pick


async def get_track_record_stats(
    session: AsyncSession,
    days: Optional[int] = None,
) -> dict[str, Any]:
    """Calculate track record statistics."""
    if days:
        from datetime import timedelta

        cutoff = date.today() - timedelta(days=days)
        stmt = select(DailyPick).where(DailyPick.date >= cutoff)
    else:
        stmt = select(DailyPick)

    result = await session.execute(stmt)
    picks = list(result.scalars().all())

    # Calculate stats for best bet
    best_bet_picks = [p for p in picks if p.best_bet_result != "pending"]
    best_bet_wins = len([p for p in best_bet_picks if p.best_bet_result == "won"])
    best_bet_total_pnl = sum(p.best_bet_pnl or 0 for p in best_bet_picks)
    best_bet_total_staked = sum(p.best_bet_stake for p in best_bet_picks)

    # Calculate stats for alternative
    alt_picks = [p for p in picks if p.alt_result != "pending"]
    alt_wins = len([p for p in alt_picks if p.alt_result == "won"])
    alt_total_pnl = sum(p.alt_pnl or 0 for p in alt_picks)
    alt_total_staked = sum(p.alt_stake for p in alt_picks)

    return {
        "best_bet": {
            "total_picks": len(best_bet_picks),
            "wins": best_bet_wins,
            "win_rate": best_bet_wins / len(best_bet_picks) if best_bet_picks else 0,
            "total_pnl": best_bet_total_pnl,
            "total_staked": best_bet_total_staked,
            "roi": best_bet_total_pnl / best_bet_total_staked if best_bet_total_staked else 0,
        },
        "alternative": {
            "total_picks": len(alt_picks),
            "wins": alt_wins,
            "win_rate": alt_wins / len(alt_picks) if alt_picks else 0,
            "total_pnl": alt_total_pnl,
            "total_staked": alt_total_staked,
            "roi": alt_total_pnl / alt_total_staked if alt_total_staked else 0,
        },
    }
