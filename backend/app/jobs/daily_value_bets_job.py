"""Daily job to scrape matches, find value bets, and send Telegram notification.

Data Flow:
1. Fetch matches from SofaScore (correct team names, leagues, kickoff times)
2. Scrape odds from Superbet (betting odds only)
3. Merge matches with odds using fuzzy team name matching
4. Fetch LLM research for all matches (BEFORE bet selection)
5. Find value bets using Dixon-Coles model + research adjustments
6. Generate and save daily picks
7. Send Telegram notification

Note: Research now INFLUENCES bet selection, not just display.
Tipster consensus and negative news can adjust model probabilities.
"""

import logging
from datetime import date
from typing import Any

from app.adapters.news_sentiment_adapter import (
    fetch_research_batch,
)
from app.adapters.sofascore_adapter import fetch_all_matches as fetch_sofascore_matches
from app.config import settings
from app.db.session import get_session
from app.repositories.daily_pick_repository import save_daily_pick
from app.repositories.match_cache_repository import MatchCacheRepository
from app.scrapers.superbet_scraper import SuperbetScraper
from app.services.daily_pick_service import generate_daily_picks
from app.services.job_status_service import update_job_progress
from app.services.match_merger_service import merge_football_matches, merge_tennis_matches
from app.services.scheduler_service import get_scheduler
from app.services.team_ratings_service import update_team_ratings_from_history
from app.services.telegram_service import get_telegram_service
from app.services.tennis_value_service import find_tennis_value_bets
from app.services.value_filter_service import find_value_bets, find_value_candidates

logger = logging.getLogger(__name__)


async def run_daily_value_bets_job() -> None:
    """Run the daily value bets job (no progress tracking)."""
    await run_daily_value_bets_job_with_progress(None)


async def run_daily_value_bets_job_with_progress(job_id: str | None) -> dict[str, Any]:
    """Run the daily value bets job with progress tracking."""
    logger.info("Starting daily value bets job")

    def update_progress(progress: int, message: str) -> None:
        if job_id:
            update_job_progress(job_id, progress, message)

    try:
        scraper = SuperbetScraper()

        # 1. Fetch matches from SofaScore (correct metadata) (0-20%)
        update_progress(5, "Fetching matches from SofaScore...")
        sofascore_data = await fetch_sofascore_matches(days_ahead=3)
        sofascore_football = sofascore_data.get("football", [])
        sofascore_tennis = sofascore_data.get("tennis", [])
        logger.info(
            f"Fetched {len(sofascore_football)} football, "
            f"{len(sofascore_tennis)} tennis matches from SofaScore"
        )
        update_progress(20, f"Fetched {len(sofascore_football)} football matches from SofaScore")

        # 2. Scrape odds from Superbet (20-45%)
        update_progress(25, "Scraping football odds from Superbet...")
        superbet_football = await scraper.scrape_all_football()
        logger.info(f"Scraped {len(superbet_football)} football odds from Superbet")
        update_progress(35, f"Scraped {len(superbet_football)} football odds")

        update_progress(40, "Scraping tennis odds from Superbet...")
        superbet_tennis = await scraper.scrape_all_tennis()
        logger.info(f"Scraped {len(superbet_tennis)} tennis odds from Superbet")
        update_progress(50, f"Scraped {len(superbet_tennis)} tennis odds")

        # 3. Merge SofaScore matches with Superbet odds (45-60%)
        update_progress(52, "Merging matches with odds...")
        matches = merge_football_matches(sofascore_football, superbet_football)
        tennis_matches = merge_tennis_matches(sofascore_tennis, superbet_tennis)
        logger.info(f"Merged: {len(matches)} football, {len(tennis_matches)} tennis matches")
        update_progress(60, f"Merged {len(matches)} football, {len(tennis_matches)} tennis")

        if not matches and not tennis_matches:
            logger.warning("No matches after merging, skipping")
            return {"football_matches": 0, "tennis_matches": 0, "value_bets": 0}

        # 4. Save matches to database
        update_progress(62, "Saving matches to database...")
        try:
            async with get_session() as session:
                repo = MatchCacheRepository(session)
                if matches:
                    football_saved = await repo.save_matches(matches, "football")
                    logger.info(f"Saved {football_saved} football matches to database")
                if tennis_matches:
                    tennis_saved = await repo.save_matches(tennis_matches, "tennis")
                    logger.info(f"Saved {tennis_saved} tennis matches to database")
        except Exception as e:
            logger.error(f"Failed to save matches to database: {e}", exc_info=True)
            raise

        # 5. Update team ratings from accumulated historical data
        update_progress(65, "Updating team ratings...")
        teams_updated = await update_team_ratings_from_history()
        logger.info(f"Updated ratings for {teams_updated} teams from historical data")

        # 6. Find value candidates FIRST (fast, no API calls) (65-70%)
        update_progress(68, "Finding value bet candidates...")
        candidates = find_value_candidates(matches, min_edge=0.05, max_candidates=30)
        logger.info(f"Found {len(candidates)} value bet candidates from {len(matches)} matches")

        # 7. Fetch research ONLY for candidates (70-85%)
        # This reduces API calls from 90+ to ~30 matches
        # 7. Fetch research for candidates in PARALLEL (70-85%)
        update_progress(70, f"Fetching research for {len(candidates)} candidates in parallel...")
        research_data: dict[str, Any] = {}

        if candidates:
            # Use parallel fetch with semaphore (5 concurrent)
            research_data = await fetch_research_batch(
                candidates, sport="football", max_concurrent=5
            )

            # Log summary for matches with predictions
            for key, research in research_data.items():
                if research.tipster_predictions:
                    logger.info(
                        f"Research for {key.replace(':', ' vs ')}: "
                        f"{len(research.tipster_predictions)} tipster predictions, "
                        f"consensus: {research.consensus}"
                    )

        logger.info(
            f"Fetched research for {len(research_data)} candidates in parallel (was {len(matches)} before)"
        )
        update_progress(85, f"Research fetched for {len(research_data)} candidates")

        # 8. Find football value bets with research integration (85-88%)
        update_progress(87, "Finding football value bets (with research)...")
        # Use candidates (which have research) for final selection
        value_bets = find_value_bets(candidates, research_data=research_data) if candidates else []
        logger.info(f"Found {len(value_bets)} football value bets (research-adjusted)")

        # 9. Find tennis value bets
        update_progress(88, "Finding tennis value bets...")
        tennis_value_bets = find_tennis_value_bets(tennis_matches) if tennis_matches else []
        logger.info(f"Found {len(tennis_value_bets)} tennis value bets")

        # 10. Generate and save daily picks
        update_progress(92, "Generating daily picks...")
        all_value_bets = []
        # Convert value bets to dict format for daily pick generation
        for bet in value_bets:
            all_value_bets.append(
                {
                    "match_id": bet.match_id,
                    "home_team": bet.home_team,
                    "away_team": bet.away_team,
                    "best_bet": bet.best_bet,
                    "odds": bet.odds,
                    "edge_percent": bet.edge_percent,
                    "model_probability": bet.model_probability,
                }
            )
        # Tennis value bets
        for tennis_bet in tennis_value_bets:
            all_value_bets.append(
                {
                    "match_id": tennis_bet.match_id,
                    "player1": tennis_bet.player1,
                    "player2": tennis_bet.player2,
                    "best_bet": tennis_bet.best_bet,
                    "odds": tennis_bet.odds,
                    "edge_percent": tennis_bet.edge_percent,
                    "model_probability": tennis_bet.model_probability,
                }
            )

        best_bet, alternative = generate_daily_picks(all_value_bets, max_legs=3, stake=10.0)

        # Save daily picks to database
        if best_bet["selections"] or alternative["selections"]:
            try:
                logger.info(
                    f"Saving daily picks: {len(best_bet['selections'])} best bet selections, "
                    f"{len(alternative['selections'])} alt selections"
                )
                async with get_session() as session:
                    await save_daily_pick(
                        session=session,
                        pick_date=date.today(),
                        best_bet_selections=best_bet["selections"],
                        best_bet_odds=best_bet["combined_odds"],
                        best_bet_confidence=best_bet.get("confidence", 0.0),
                        alt_selections=alternative["selections"],
                        alt_odds=alternative["combined_odds"],
                        alt_confidence=alternative.get("confidence", 0.0),
                        best_bet_stake=best_bet.get("stake", 10.0),
                        alt_stake=alternative.get("stake", 50.0),
                    )
                    logger.info("Saved daily picks to database successfully")
            except Exception as e:
                logger.error(f"Failed to save daily picks to database: {e}", exc_info=True)
        else:
            logger.warning("No selections to save - best_bet and alternative both empty")

        # 11. Send Telegram notification with daily picks (95-100%)
        update_progress(95, "Sending Telegram notification...")
        telegram = get_telegram_service()
        await telegram.send_daily_picks(
            target_date=date.today(),
            best_bet=best_bet,
            alternative=alternative,
        )

        logger.info("Daily value bets job completed successfully")
        update_progress(100, "Completed")

        return {
            "football_matches": len(matches),
            "tennis_matches": len(tennis_matches),
            "football_value_bets": len(value_bets),
            "tennis_value_bets": len(tennis_value_bets),
        }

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
