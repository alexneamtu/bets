"""Periodic job to refresh match data from SofaScore.

This job runs frequently (every 15 minutes) to keep match metadata fresh.
It does NOT scrape odds - that's done by the daily value bets job.
It only updates match kickoff times and status from SofaScore.
"""

import logging
from typing import Any

from app.adapters.sofascore_adapter import fetch_all_matches as fetch_sofascore_matches
from app.config import settings
from app.services.matches_cache import (
    load_matches_from_cache,
    load_tennis_from_cache,
    save_matches_to_cache,
    save_tennis_to_cache,
)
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

        # Load existing cached matches (to preserve odds)
        cached_football, _ = load_matches_from_cache()
        cached_tennis, _ = load_tennis_from_cache()

        # Build lookup maps for existing matches with odds
        football_odds_map: dict[tuple[str, str], dict[str, Any]] = {}
        for match in cached_football:
            key = (match.get("home_team", ""), match.get("away_team", ""))
            if match.get("odds"):
                football_odds_map[key] = match.get("odds")

        tennis_odds_map: dict[tuple[str, str], dict[str, Any]] = {}
        for match in cached_tennis:
            key = (match.get("player1", ""), match.get("player2", ""))
            if match.get("odds"):
                tennis_odds_map[key] = match.get("odds")

        # Update SofaScore matches with existing odds
        updated_football = []
        for match in sofascore_football:
            key = (match.get("home_team", ""), match.get("away_team", ""))
            if key in football_odds_map:
                match["odds"] = football_odds_map[key]
            updated_football.append(match)

        updated_tennis = []
        for match in sofascore_tennis:
            key = (match.get("player1", ""), match.get("player2", ""))
            if key in tennis_odds_map:
                match["odds"] = tennis_odds_map[key]
            updated_tennis.append(match)

        # Save to cache (merge=False to replace with fresh data)
        if updated_football:
            save_matches_to_cache(updated_football, merge=False)
            logger.info(f"Saved {len(updated_football)} football matches to cache")

        if updated_tennis:
            save_tennis_to_cache(updated_tennis, merge=False)
            logger.info(f"Saved {len(updated_tennis)} tennis matches to cache")

        result = {
            "status": "success",
            "football_matches": len(updated_football),
            "tennis_matches": len(updated_tennis),
            "football_with_odds": sum(1 for m in updated_football if m.get("odds")),
            "tennis_with_odds": sum(1 for m in updated_tennis if m.get("odds")),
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
