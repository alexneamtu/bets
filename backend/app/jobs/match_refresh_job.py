"""Periodic job to refresh match data from SofaScore.

This job runs frequently (every 15 minutes) to keep match metadata fresh.
It does NOT scrape odds - that's done by the daily value bets job.
It only updates match kickoff times and status from SofaScore.
"""

import logging
from typing import Any

from app.adapters.sofascore_adapter import fetch_all_matches as fetch_sofascore_matches
from app.config import settings
from app.db.session import get_session
from app.repositories.match_cache_repository import MatchCacheRepository
from app.services.scheduler_service import get_scheduler

logger = logging.getLogger(__name__)


async def run_match_refresh_job() -> dict[str, Any]:
    """Refresh match data from SofaScore to keep kickoff times current."""
    logger.info("Starting match refresh job")

    try:
        # Fetch latest match data from SofaScore
        sofascore_data = await fetch_sofascore_matches(days_ahead=3)
        sofascore_football = sofascore_data.get("football", [])
        sofascore_tennis = sofascore_data.get("tennis", [])

        logger.info(
            f"Fetched {len(sofascore_football)} football, "
            f"{len(sofascore_tennis)} tennis matches from SofaScore"
        )

        async with get_session() as session:
            repo = MatchCacheRepository(session)

            # Load existing cached matches from database (to preserve odds)
            cached_football, _ = await repo.load_matches("football")
            cached_tennis, _ = await repo.load_matches("tennis")

            # Build lookup maps for existing matches with odds and match_id
            football_cache_map: dict[tuple[str, str], dict[str, Any]] = {}
            for match in cached_football:
                key = (match.get("home_team", ""), match.get("away_team", ""))
                cached_data: dict[str, Any] = {}
                if match.get("home_win_odds"):
                    cached_data["home_win_odds"] = match.get("home_win_odds")
                    cached_data["draw_odds"] = match.get("draw_odds")
                    cached_data["away_win_odds"] = match.get("away_win_odds")
                # Preserve match_id from previous merge (important for daily picks links)
                if match.get("match_id"):
                    cached_data["match_id"] = match.get("match_id")
                if cached_data:
                    football_cache_map[key] = cached_data

            tennis_cache_map: dict[tuple[str, str], dict[str, Any]] = {}
            for match in cached_tennis:
                key = (match.get("player1", ""), match.get("player2", ""))
                cached_data = {}
                if match.get("player1_odds"):
                    cached_data["player1_odds"] = match.get("player1_odds")
                    cached_data["player2_odds"] = match.get("player2_odds")
                # Preserve match_id from previous merge (important for daily picks links)
                if match.get("match_id"):
                    cached_data["match_id"] = match.get("match_id")
                if cached_data:
                    tennis_cache_map[key] = cached_data

            # Update SofaScore matches with existing odds and match_id
            updated_football = []
            for match in sofascore_football:
                key = (match.get("home_team", ""), match.get("away_team", ""))
                if key in football_cache_map:
                    match.update(football_cache_map[key])
                # Ensure match_id is set (use sofascore_id if not preserved from cache)
                if not match.get("match_id") and match.get("sofascore_id"):
                    match["match_id"] = match["sofascore_id"]
                updated_football.append(match)

            updated_tennis = []
            for match in sofascore_tennis:
                key = (match.get("player1", ""), match.get("player2", ""))
                if key in tennis_cache_map:
                    match.update(tennis_cache_map[key])
                # Ensure match_id is set (use sofascore_id if not preserved from cache)
                if not match.get("match_id") and match.get("sofascore_id"):
                    match["match_id"] = match["sofascore_id"]
                updated_tennis.append(match)

            # Save to database
            football_saved = 0
            tennis_saved = 0
            if updated_football:
                football_saved = await repo.save_matches(updated_football, "football")
                logger.info(f"Saved {football_saved} football matches to database")

            if updated_tennis:
                tennis_saved = await repo.save_matches(updated_tennis, "tennis")
                logger.info(f"Saved {tennis_saved} tennis matches to database")

        result = {
            "status": "success",
            "football_matches": len(updated_football),
            "tennis_matches": len(updated_tennis),
            "football_with_odds": sum(1 for m in updated_football if m.get("home_win_odds")),
            "tennis_with_odds": sum(1 for m in updated_tennis if m.get("player1_odds")),
        }

        logger.info(f"Match refresh completed: {result}")
        return result

    except Exception as e:
        logger.error(f"Match refresh job failed: {e}", exc_info=True)
        return {"status": "error", "error": str(e)}


def schedule_match_refresh_job() -> None:
    """Schedule the match refresh job to run every 15 minutes."""
    scheduler = get_scheduler()

    # Run every 15 minutes
    scheduler.add_job(
        run_match_refresh_job,
        trigger="interval",
        minutes=settings.match_refresh_interval_minutes,
        id="match_refresh_job",
        replace_existing=True,
    )

    logger.info(
        f"Scheduled match refresh job every {settings.match_refresh_interval_minutes} minutes"
    )
