"""Repository for odds data access"""

from datetime import datetime, timedelta
from typing import Any, Optional
from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import ScrapedOdds, ScrapeJob


class OddsRepository:
    """Data access layer for scraped odds"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def save_odds(
        self,
        odds_data: list[dict[str, Any]],
        bookmaker: str = "superbet"
    ) -> None:
        """
        Save odds to database, managing is_latest flag.

        For each match, marks previous odds as not latest before inserting new odds.

        Args:
            odds_data: List of odds dictionaries with match_id and odds values
            bookmaker: Bookmaker name (default: superbet)
        """
        for odds_dict in odds_data:
            match_id = odds_dict["match_id"]

            # Mark previous odds as not latest
            await self.session.execute(
                update(ScrapedOdds)
                .where(
                    ScrapedOdds.match_id == match_id,
                    ScrapedOdds.bookmaker == bookmaker
                )
                .values(is_latest=False)
            )

            # Insert new odds as latest
            new_odds = ScrapedOdds(
                match_id=match_id,
                bookmaker=bookmaker,
                home_win_odds=odds_dict["home_win_odds"],
                draw_odds=odds_dict["draw_odds"],
                away_win_odds=odds_dict["away_win_odds"],
                is_latest=True
            )
            self.session.add(new_odds)

        await self.session.commit()

    async def get_latest_odds(
        self,
        match_id: int,
        bookmaker: str = "superbet"
    ) -> Optional[ScrapedOdds]:
        """
        Get the latest odds for a specific match.

        Args:
            match_id: Match identifier
            bookmaker: Bookmaker name (default: superbet)

        Returns:
            Latest ScrapedOdds record or None if not found
        """
        result = await self.session.execute(
            select(ScrapedOdds)
            .where(
                ScrapedOdds.match_id == match_id,
                ScrapedOdds.bookmaker == bookmaker,
                ScrapedOdds.is_latest == True
            )
        )
        return result.scalar_one_or_none()

    async def get_historical_odds(
        self,
        match_id: int,
        bookmaker: str = "superbet"
    ) -> list[ScrapedOdds]:
        """
        Get all historical odds for a match.

        Args:
            match_id: Match identifier
            bookmaker: Bookmaker name (default: superbet)

        Returns:
            List of ScrapedOdds records ordered by scraped_at descending
        """
        result = await self.session.execute(
            select(ScrapedOdds)
            .where(
                ScrapedOdds.match_id == match_id,
                ScrapedOdds.bookmaker == bookmaker
            )
            .order_by(ScrapedOdds.scraped_at.desc())
        )
        return list(result.scalars().all())

    async def count_recent_scrapes(self, hours: int = 1) -> int:
        """
        Count scrape jobs within the last N hours.

        Used for rate limiting to avoid overwhelming bookmaker sites.

        Args:
            hours: Number of hours to look back (default: 1)

        Returns:
            Number of scrape jobs started within the time window
        """
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)

        result = await self.session.execute(
            select(func.count(ScrapeJob.id))
            .where(ScrapeJob.started_at >= cutoff_time)
        )
        return result.scalar_one()

    async def create_scrape_job(
        self,
        status: str = "pending",
        user_agent: Optional[str] = None
    ) -> int:
        """
        Create a new scrape job record.

        Args:
            status: Initial status (default: pending)
            user_agent: User agent string used for scraping

        Returns:
            ID of the created scrape job
        """
        job = ScrapeJob(
            status=status,
            user_agent=user_agent
        )
        self.session.add(job)
        await self.session.commit()
        await self.session.refresh(job)
        return job.id

    async def update_scrape_job(
        self,
        job_id: int,
        status: str,
        matches_found: int = 0,
        error_message: Optional[str] = None
    ) -> None:
        """
        Update scrape job with completion status.

        Args:
            job_id: Scrape job identifier
            status: Final status (success or failed)
            matches_found: Number of matches scraped
            error_message: Error details if failed
        """
        await self.session.execute(
            update(ScrapeJob)
            .where(ScrapeJob.id == job_id)
            .values(
                status=status,
                completed_at=datetime.utcnow(),
                matches_found=matches_found,
                error_message=error_message
            )
        )
        await self.session.commit()

    async def get_scrape_job(self, job_id: int) -> Optional[ScrapeJob]:
        """
        Get a scrape job by ID.

        Args:
            job_id: Scrape job identifier

        Returns:
            ScrapeJob record or None if not found
        """
        result = await self.session.execute(
            select(ScrapeJob).where(ScrapeJob.id == job_id)
        )
        return result.scalar_one_or_none()
