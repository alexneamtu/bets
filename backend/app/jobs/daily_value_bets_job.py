"""Daily job to scrape matches, find value bets, and send Telegram notification."""

import logging
from datetime import date

from app.adapters.news_sentiment_adapter import fetch_match_research
from app.config import settings
from app.scrapers.superbet_scraper import SuperbetScraper
from app.services.matches_cache import save_matches_to_cache, save_tennis_to_cache
from app.services.scheduler_service import get_scheduler
from app.services.team_ratings_service import update_team_ratings_from_history
from app.services.telegram_service import get_telegram_service
from app.services.tennis_value_service import find_tennis_value_bets
from app.services.value_filter_service import find_value_bets

logger = logging.getLogger(__name__)


async def run_daily_value_bets_job() -> None:
    """Run the daily value bets job."""
    logger.info("Starting daily value bets job")

    try:
        scraper = SuperbetScraper()

        # 1. Scrape all football matches
        matches = await scraper.scrape_all_football()
        logger.info(f"Scraped {len(matches)} football matches")

        # 1.1 Scrape tennis matches
        tennis_matches = await scraper.scrape_all_tennis()
        logger.info(f"Scraped {len(tennis_matches)} tennis matches")

        if not matches and not tennis_matches:
            logger.warning("No matches scraped, skipping")
            return

        # 1.5 Save to cache for API access (merges with historical data)
        if matches:
            save_matches_to_cache(matches)
        if tennis_matches:
            save_tennis_to_cache(tennis_matches)

        # 1.6 Update team ratings from accumulated historical data
        teams_updated = update_team_ratings_from_history()
        logger.info(f"Updated ratings for {teams_updated} teams from historical data")

        # 2. Find football value bets (now uses updated ratings)
        value_bets = find_value_bets(matches) if matches else []
        logger.info(f"Found {len(value_bets)} football value bets")

        # 2.1 Find tennis value bets
        tennis_value_bets = find_tennis_value_bets(tennis_matches) if tennis_matches else []
        logger.info(f"Found {len(tennis_value_bets)} tennis value bets")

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
            tennis_value_bets=tennis_value_bets,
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
