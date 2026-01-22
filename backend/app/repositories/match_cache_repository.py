"""Repository for scraped match cache data access."""

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import ScrapedMatchCache

logger = logging.getLogger(__name__)


class MatchCacheRepository:
    """Data access layer for scraped match cache."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def save_matches(
        self,
        matches: list[dict[str, Any]],
        sport: str = "football",
    ) -> int:
        """
        Save matches to database cache with upsert.

        Args:
            matches: List of match dictionaries
            sport: Sport type (football or tennis)

        Returns:
            Number of matches saved
        """
        if not matches:
            return 0

        # Use naive UTC datetime for PostgreSQL TIMESTAMP WITHOUT TIME ZONE
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        saved_count = 0

        for match in matches:
            # Handle different field names for football vs tennis
            if sport == "tennis":
                home_team = match.get("player1", "")
                away_team = match.get("player2", "")
                home_odds = match.get("odds1", 0)
                away_odds = match.get("odds2", 0)
                draw_odds = None
            else:
                home_team = match.get("home_team", "")
                away_team = match.get("away_team", "")
                home_odds = match.get("home_win_odds", 0)
                away_odds = match.get("away_win_odds", 0)
                draw_odds = match.get("draw_odds")

            # Parse kickoff time - convert to naive UTC
            kickoff = match.get("kickoff")
            if isinstance(kickoff, str):
                try:
                    kickoff_dt = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
                    # Strip timezone to get naive datetime
                    kickoff = kickoff_dt.replace(tzinfo=None)
                except ValueError:
                    kickoff = now
            elif isinstance(kickoff, datetime):
                # Strip timezone if present
                kickoff = kickoff.replace(tzinfo=None)

            league = match.get("league", match.get("tournament", "Unknown"))

            # Upsert using PostgreSQL ON CONFLICT
            stmt = insert(ScrapedMatchCache).values(
                sport=sport,
                home_team=home_team,
                away_team=away_team,
                league=league,
                kickoff=kickoff,
                home_odds=home_odds,
                draw_odds=draw_odds,
                away_odds=away_odds,
                scraped_at=now,
                match_data=json.dumps(match, default=str),
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_match_cache",
                set_={
                    "home_odds": stmt.excluded.home_odds,
                    "draw_odds": stmt.excluded.draw_odds,
                    "away_odds": stmt.excluded.away_odds,
                    "scraped_at": stmt.excluded.scraped_at,
                    "match_data": stmt.excluded.match_data,
                },
            )
            await self.session.execute(stmt)
            saved_count += 1

        await self.session.commit()
        logger.info(f"Saved {saved_count} {sport} matches to database cache")
        return saved_count

    async def load_matches(
        self,
        sport: str = "football",
        max_age_minutes: Optional[int] = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """
        Load matches from database cache.

        Args:
            sport: Sport type to load
            max_age_minutes: Maximum age of matches to return (None = all)

        Returns:
            Tuple of (matches list, metadata dict or None if empty)
        """
        query = select(ScrapedMatchCache).where(ScrapedMatchCache.sport == sport)

        if max_age_minutes is not None:
            cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
                minutes=max_age_minutes
            )
            query = query.where(ScrapedMatchCache.scraped_at >= cutoff)

        # Order by kickoff time
        query = query.order_by(ScrapedMatchCache.kickoff)

        result = await self.session.execute(query)
        rows = result.scalars().all()

        if not rows:
            return [], None

        matches = []
        oldest_scrape = None
        newest_scrape = None

        for row in rows:
            # Parse the stored JSON match data
            if row.match_data:
                match = json.loads(row.match_data)
            else:
                # Reconstruct from columns if no JSON data
                if sport == "tennis":
                    match = {
                        "player1": row.home_team,
                        "player2": row.away_team,
                        "tournament": row.league,
                        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
                        "odds1": float(row.home_odds),
                        "odds2": float(row.away_odds),
                    }
                else:
                    match = {
                        "home_team": row.home_team,
                        "away_team": row.away_team,
                        "league": row.league,
                        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
                        "home_win_odds": float(row.home_odds),
                        "draw_odds": float(row.draw_odds) if row.draw_odds else None,
                        "away_win_odds": float(row.away_odds),
                    }
            matches.append(match)

            # Track scrape times
            if oldest_scrape is None or row.scraped_at < oldest_scrape:
                oldest_scrape = row.scraped_at
            if newest_scrape is None or row.scraped_at > newest_scrape:
                newest_scrape = row.scraped_at

        # Calculate age
        if newest_scrape:
            age_minutes = (
                datetime.now(timezone.utc).replace(tzinfo=None) - newest_scrape
            ).total_seconds() / 60
        else:
            age_minutes = 9999

        cache_ttl_minutes = settings.scraping_cache_ttl // 60
        is_fresh = age_minutes < cache_ttl_minutes

        metadata = {
            "data_source": "database",
            "scraped_at": newest_scrape.isoformat() if newest_scrape else None,
            "freshness": "fresh" if is_fresh else "stale",
            "minutes_old": int(age_minutes),
            "matches_count": len(matches),
        }

        logger.info(
            f"Loaded {len(matches)} {sport} matches from database "
            f"(age: {int(age_minutes)} min, fresh: {is_fresh})"
        )
        return matches, metadata

    async def clear_old_matches(self, max_age_hours: int = 24) -> int:
        """
        Clear matches older than specified age.

        Args:
            max_age_hours: Maximum age in hours

        Returns:
            Number of matches deleted
        """
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=max_age_hours)
        stmt = delete(ScrapedMatchCache).where(ScrapedMatchCache.scraped_at < cutoff)
        result = await self.session.execute(stmt)
        await self.session.commit()
        deleted: int = getattr(result, "rowcount", 0) or 0
        logger.info(f"Cleared {deleted} old matches from database cache")
        return deleted

    async def clear_all(self, sport: Optional[str] = None) -> int:
        """
        Clear all cached matches.

        Args:
            sport: Optional sport to clear (None = clear all)

        Returns:
            Number of matches deleted
        """
        stmt = delete(ScrapedMatchCache)
        if sport:
            stmt = stmt.where(ScrapedMatchCache.sport == sport)
        result = await self.session.execute(stmt)
        await self.session.commit()
        deleted: int = getattr(result, "rowcount", 0) or 0
        logger.info(f"Cleared {deleted} matches from database cache")
        return deleted
