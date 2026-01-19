"""Daily job to scrape matches, find value bets, and send Telegram notification."""

import logging
from datetime import date

from app.adapters.news_sentiment_adapter import fetch_match_research
from app.config import settings
from app.scrapers.superbet_scraper import SuperbetScraper
from app.services.matches_cache import save_matches_to_cache
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service
from app.services.value_filter_service import find_value_bets

logger = logging.getLogger(__name__)


async def run_daily_value_bets_job() -> None:
    """Run the daily value bets job."""
    logger.info("Starting daily value bets job")

    try:
        # 1. Scrape all football matches
        scraper = SuperbetScraper()
        matches = await scraper.scrape_all_football()
        logger.info(f"Scraped {len(matches)} matches")

        if not matches:
            logger.warning("No matches scraped, skipping")
            return

        # 1.5 Save to cache for API access
        save_matches_to_cache(matches)

        # 2. Find value bets
        value_bets = find_value_bets(matches)
        logger.info(f"Found {len(value_bets)} value bets")

        # 3. Enhance top bets with LLM news (only for value bets to save credits)
        for bet in value_bets:
            try:
                research = await fetch_match_research(
                    bet.match_id,
                    bet.home_team,
                    bet.away_team,
                )
                # Extract key factors for notification
                if research.key_factors:
                    bet.key_factors = research.key_factors[:2]
                # Create news summary from key factors
                if research.news_items:
                    # Summarize injuries/suspensions
                    negative_news = [
                        n.headline
                        for n in research.news_items
                        if n.sentiment == "negative" and n.category in ("injury", "suspension")
                    ]
                    if negative_news:
                        bet.news_summary = "; ".join(negative_news[:2])
            except Exception as e:
                logger.warning(
                    f"Failed to get research for {bet.home_team} vs {bet.away_team}: {e}"
                )

        # 4. Get yesterday's summary (placeholder - implement with DB later)
        yesterday_summary = None  # TODO: Get from recommendation repository

        # 5. Send Telegram notification
        telegram = get_telegram_service()
        await telegram.send_daily_value_bets(
            value_bets=value_bets,
            target_date=date.today(),
            yesterday_summary=yesterday_summary,
        )

        # 6. Save recommendations to database (placeholder)
        # TODO: Save to recommendation repository

        logger.info("Daily value bets job completed successfully")

    except Exception as e:
        logger.error(f"Daily value bets job failed: {e}")
        raise


def schedule_daily_value_bets_job() -> None:
    """Schedule the daily value bets job."""
    scheduler = get_scheduler()

    scheduler.add_job(
        run_daily_value_bets_job,
        trigger="cron",
        hour=settings.daily_scrape_hour,
        minute=settings.daily_scrape_minute,
        id="daily_value_bets",
        replace_existing=True,
    )

    logger.info(
        f"Scheduled daily value bets job at "
        f"{settings.daily_scrape_hour:02d}:{settings.daily_scrape_minute:02d} "
        f"{settings.scheduler_timezone}"
    )
