"""Job to check match results and update recommendations."""

import logging
from datetime import date, timedelta
from typing import Any, Optional

import httpx

from app.config import settings
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service

logger = logging.getLogger(__name__)

# Free football results API (football-data.org free tier)
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/matches"


async def fetch_match_result(
    home_team: str,
    away_team: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch match result from football-data.org API."""
    # Note: This is a placeholder. In production, you'd need proper team name matching
    # and potentially a paid API for better coverage.
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            headers: dict[str, str] = {}
            if hasattr(settings, "football_data_api_key") and settings.football_data_api_key:
                headers["X-Auth-Token"] = settings.football_data_api_key

            response = await client.get(
                FOOTBALL_DATA_URL,
                params={
                    "dateFrom": match_date.isoformat(),
                    "dateTo": match_date.isoformat(),
                },
                headers=headers,
            )

            if response.status_code != 200:
                logger.warning(f"Football data API returned {response.status_code}")
                return None

            data = response.json()
            matches = data.get("matches", [])

            # Try to find matching match (simplified matching)
            for match in matches:
                home = match.get("homeTeam", {}).get("name", "").lower()
                away = match.get("awayTeam", {}).get("name", "").lower()

                if home_team.lower() in home and away_team.lower() in away:
                    score = match.get("score", {}).get("fullTime", {})
                    return {
                        "home_score": score.get("home"),
                        "away_score": score.get("away"),
                        "status": match.get("status"),
                    }

    except Exception as e:
        logger.error(f"Error fetching match result: {e}")

    return None


def determine_outcome(
    best_bet: str,
    home_score: Optional[int],
    away_score: Optional[int],
) -> str:
    """Determine if the bet won or lost."""
    if home_score is None or away_score is None:
        return "void"

    if best_bet == "Home":
        return "won" if home_score > away_score else "lost"
    elif best_bet == "Away":
        return "won" if away_score > home_score else "lost"
    elif best_bet == "Draw":
        return "won" if home_score == away_score else "lost"

    return "void"


async def run_results_checker_job() -> None:
    """Run the results checker job."""
    logger.info("Starting results checker job")

    try:
        # TODO: Get pending recommendations from database
        # pending_recs = await get_pending_results(session)

        # Placeholder for now
        results: list[dict[str, Any]] = []
        monthly_profit = 0.0

        # Send results summary
        if results:
            telegram = get_telegram_service()
            yesterday = date.today() - timedelta(days=1)
            await telegram.send_results_summary(
                results=results,
                target_date=yesterday,
                monthly_profit=monthly_profit,
            )

        logger.info("Results checker job completed")

    except Exception as e:
        logger.error(f"Results checker job failed: {e}")
        raise


def schedule_results_checker_job() -> None:
    """Schedule the results checker job."""
    scheduler = get_scheduler()

    scheduler.add_job(
        run_results_checker_job,
        trigger="cron",
        hour=settings.results_check_hour,
        minute=settings.results_check_minute,
        id="results_checker",
        replace_existing=True,
    )

    logger.info(
        f"Scheduled results checker job at "
        f"{settings.results_check_hour:02d}:{settings.results_check_minute:02d} "
        f"{settings.scheduler_timezone}"
    )
