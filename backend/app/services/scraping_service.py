"""Scraping orchestration service"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Match as MatchModel
from app.db.models import ScrapedOdds, Team
from app.repositories.odds_repository import OddsRepository

logger = logging.getLogger(__name__)


@dataclass
class MatchesMetadata:
    """Metadata about scraped matches"""

    data_source: str  # "scraped" | "cached" | "mock"
    scraped_at: datetime
    freshness: str  # "fresh" | "stale" | "mock"
    minutes_old: int
    matches_count: int


@dataclass
class MatchesResponse:
    """Response containing matches and metadata"""

    matches: list[dict[str, Any]]
    metadata: MatchesMetadata


class ScrapingService:
    """Orchestrates scraping with caching and fallback logic"""

    def __init__(self, repository: OddsRepository, scraper: Any):
        self.repository = repository
        self.scraper = scraper
        self._session: AsyncSession = repository.session

    async def get_matches(self, force_refresh: bool = False) -> MatchesResponse:
        """
        Get matches with odds using caching and fallback.

        Args:
            force_refresh: If True, bypass cache and scrape fresh data

        Returns:
            MatchesResponse with matches and freshness metadata
        """
        if force_refresh:
            return await self._scrape_fresh_matches()

        if not await self._check_rate_limit():
            logger.warning("Rate limit exceeded, using cached data")
            cached = await self._get_cached_matches()
            if cached:
                return cached
            return self._empty_response()

        cached_response = await self._get_cached_matches()

        if cached_response is not None:
            cache_ttl_minutes = settings.scraping_cache_ttl // 60
            if cached_response.metadata.minutes_old < cache_ttl_minutes:
                logger.info("Using fresh cached data")
                return cached_response

            logger.info("Cache is stale, attempting fresh scrape")
            try:
                return await self._scrape_fresh_matches()
            except Exception as e:
                logger.error(f"Fresh scrape failed: {e}, returning stale cache")
                return cached_response

        logger.info("No cached data, scraping now")
        return await self._scrape_fresh_matches()

    async def _check_rate_limit(self) -> bool:
        """Check if rate limit allows scraping"""
        recent_scrapes = await self.repository.count_recent_scrapes(hours=1)
        limit = settings.scraping_rate_limit_per_hour

        if recent_scrapes >= limit:
            logger.warning(f"Rate limit reached: {recent_scrapes} >= {limit}")
            return False
        return True

    async def _get_cached_matches(self) -> MatchesResponse | None:
        """Get matches from database cache"""
        result = await self._session.execute(
            select(ScrapedOdds)
            .where(ScrapedOdds.is_latest == True)  # noqa: E712
            .order_by(ScrapedOdds.scraped_at.desc())
        )
        cached_odds = result.scalars().all()

        if not cached_odds:
            return None

        latest_scraped_at = cached_odds[0].scraped_at
        now = datetime.now(timezone.utc)

        if latest_scraped_at.tzinfo is None:
            latest_scraped_at = latest_scraped_at.replace(tzinfo=timezone.utc)

        age = now - latest_scraped_at
        minutes_old = int(age.total_seconds() / 60)

        cache_ttl_minutes = settings.scraping_cache_ttl // 60
        freshness = "fresh" if minutes_old < cache_ttl_minutes else "stale"

        matches = []
        for odds in cached_odds:
            match_dict = await self._build_match_dict_from_odds(odds)
            if match_dict:
                matches.append(match_dict)

        metadata = MatchesMetadata(
            data_source="cached",
            scraped_at=latest_scraped_at,
            freshness=freshness,
            minutes_old=minutes_old,
            matches_count=len(matches),
        )

        return MatchesResponse(matches=matches, metadata=metadata)

    async def _build_match_dict_from_odds(self, odds: ScrapedOdds) -> dict[str, Any] | None:
        """Build match dictionary from scraped odds"""
        if odds.match_id is None:
            return None

        result = await self._session.execute(
            select(MatchModel).where(MatchModel.id == odds.match_id)
        )
        match = result.scalar_one_or_none()

        if match is None:
            return None

        home_team_result = await self._session.execute(
            select(Team).where(Team.id == match.home_competitor_id)
        )
        home_team = home_team_result.scalar_one_or_none()

        away_team_result = await self._session.execute(
            select(Team).where(Team.id == match.away_competitor_id)
        )
        away_team = away_team_result.scalar_one_or_none()

        return {
            "match_id": match.id,
            "home_team": home_team.name if home_team else "Unknown",
            "away_team": away_team.name if away_team else "Unknown",
            "home_win_odds": float(odds.home_win_odds),
            "draw_odds": float(odds.draw_odds),
            "away_win_odds": float(odds.away_win_odds),
            "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        }

    async def _scrape_fresh_matches(self) -> MatchesResponse:
        """Scrape fresh matches from bookmaker"""
        job_id = await self.repository.create_scrape_job(
            status="pending",
            user_agent="ScrapingService",
        )

        try:
            logger.info("Starting fresh scrape...")
            matches_data = await self.scraper.scrape_liga1_matches()

            if not matches_data:
                await self.repository.update_scrape_job(
                    job_id=job_id,
                    status="success",
                    matches_found=0,
                )
                return self._empty_response(data_source="scraped")

            odds_to_save = []
            for idx, match_data in enumerate(matches_data):
                odds_to_save.append(
                    {
                        "match_id": idx + 1,
                        "home_win_odds": match_data["home_win_odds"],
                        "draw_odds": match_data["draw_odds"],
                        "away_win_odds": match_data["away_win_odds"],
                    }
                )

            await self.repository.save_odds(odds_to_save)

            await self.repository.update_scrape_job(
                job_id=job_id,
                status="success",
                matches_found=len(matches_data),
            )

            matches = []
            for idx, match_data in enumerate(matches_data):
                matches.append(
                    {
                        "match_id": idx + 1,
                        "home_team": match_data["home_team"],
                        "away_team": match_data["away_team"],
                        "home_win_odds": match_data["home_win_odds"],
                        "draw_odds": match_data["draw_odds"],
                        "away_win_odds": match_data["away_win_odds"],
                        "kickoff": match_data.get("kickoff"),
                    }
                )

            metadata = MatchesMetadata(
                data_source="scraped",
                scraped_at=datetime.now(timezone.utc),
                freshness="fresh",
                minutes_old=0,
                matches_count=len(matches),
            )

            logger.info(f"Successfully scraped {len(matches)} matches")
            return MatchesResponse(matches=matches, metadata=metadata)

        except Exception as e:
            await self.repository.update_scrape_job(
                job_id=job_id,
                status="failed",
                error_message=str(e),
            )

            logger.error(f"Scraping failed: {e}")

            cached = await self._get_cached_matches()
            if cached:
                logger.info("Falling back to cached data after scrape failure")
                return cached

            logger.warning("No cache available, returning empty")
            return self._empty_response()

    def _empty_response(self, data_source: str = "mock") -> MatchesResponse:
        """Return empty response when no data available"""
        metadata = MatchesMetadata(
            data_source=data_source,
            scraped_at=datetime.now(timezone.utc),
            freshness="fresh" if data_source == "scraped" else "mock",
            minutes_old=0,
            matches_count=0,
        )
        return MatchesResponse(matches=[], metadata=metadata)
