"""Repository for research cache data access."""

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ResearchCache
from app.models.match import MatchResearch, NewsItem, TipsterPrediction

logger = logging.getLogger(__name__)

# Default cache TTL: 6 hours (research doesn't change frequently)
DEFAULT_CACHE_TTL_HOURS = 6


class ResearchCacheRepository:
    """Data access layer for research cache."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_cached_research(
        self,
        home_team: str,
        away_team: str,
        sport: str = "football",
        max_age_hours: int = DEFAULT_CACHE_TTL_HOURS,
    ) -> Optional[MatchResearch]:
        """
        Get cached research for a match if it exists and is fresh.

        Args:
            home_team: Home team name
            away_team: Away team name
            sport: Sport type (football or tennis)
            max_age_hours: Maximum age of cache to consider valid

        Returns:
            MatchResearch if found and fresh, None otherwise
        """
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=max_age_hours)

        query = (
            select(ResearchCache)
            .where(ResearchCache.home_team == home_team)
            .where(ResearchCache.away_team == away_team)
            .where(ResearchCache.sport == sport)
            .where(ResearchCache.fetched_at >= cutoff)
        )

        result = await self.session.execute(query)
        row = result.scalar_one_or_none()

        if not row:
            return None

        try:
            data = json.loads(row.research_data)
            return self._deserialize_research(data, row.fetched_at)
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to deserialize cached research: {e}")
            return None

    async def save_research(
        self,
        research: MatchResearch,
        sport: str = "football",
    ) -> None:
        """
        Save research to cache with upsert.

        Args:
            research: MatchResearch to cache
            sport: Sport type
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        data = self._serialize_research(research)

        stmt = insert(ResearchCache).values(
            home_team=research.home_team,
            away_team=research.away_team,
            sport=sport,
            research_data=json.dumps(data),
            fetched_at=now,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_research_cache",
            set_={
                "research_data": stmt.excluded.research_data,
                "fetched_at": stmt.excluded.fetched_at,
            },
        )

        await self.session.execute(stmt)
        await self.session.commit()
        logger.debug(f"Cached research for {research.home_team} vs {research.away_team}")

    async def clear_old_research(self, max_age_hours: int = 24) -> int:
        """
        Clear research older than specified age.

        Args:
            max_age_hours: Maximum age in hours

        Returns:
            Number of entries deleted
        """
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=max_age_hours)
        stmt = delete(ResearchCache).where(ResearchCache.fetched_at < cutoff)
        result = await self.session.execute(stmt)
        await self.session.commit()
        deleted: int = getattr(result, "rowcount", 0) or 0
        logger.info(f"Cleared {deleted} old research entries from cache")
        return deleted

    def _serialize_research(self, research: MatchResearch) -> dict[str, Any]:
        """Serialize MatchResearch to dict for JSON storage."""
        return {
            "match_id": research.match_id,
            "home_team": research.home_team,
            "away_team": research.away_team,
            "news_items": [
                {
                    "headline": n.headline,
                    "source": n.source,
                    "url": n.url,
                    "sentiment": n.sentiment,
                    "category": n.category,
                }
                for n in research.news_items
            ],
            "tipster_predictions": [
                {
                    "source": t.source,
                    "prediction": t.prediction,
                    "confidence": t.confidence,
                    "reasoning": t.reasoning,
                }
                for t in research.tipster_predictions
            ],
            "consensus": research.consensus,
            "key_factors": research.key_factors,
        }

    def _deserialize_research(
        self,
        data: dict[str, Any],
        fetched_at: datetime,
    ) -> MatchResearch:
        """Deserialize dict to MatchResearch."""
        news_items = [
            NewsItem(
                headline=n["headline"],
                source=n["source"],
                url=n.get("url", ""),
                sentiment=n.get("sentiment", "neutral"),
                category=n.get("category", "general"),
            )
            for n in data.get("news_items", [])
        ]

        tipster_predictions = [
            TipsterPrediction(
                source=t["source"],
                prediction=t["prediction"],
                confidence=t.get("confidence", "medium"),
                reasoning=t.get("reasoning", ""),
            )
            for t in data.get("tipster_predictions", [])
        ]

        return MatchResearch(
            match_id=data.get("match_id", 0),
            home_team=data["home_team"],
            away_team=data["away_team"],
            news_items=news_items,
            tipster_predictions=tipster_predictions,
            consensus=data.get("consensus", ""),
            key_factors=data.get("key_factors", []),
            fetched_at=fetched_at.replace(tzinfo=timezone.utc),
            cached=True,
        )
