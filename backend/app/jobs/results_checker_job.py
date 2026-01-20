"""Job to check match results and update recommendations."""

import asyncio
import json
import logging
from datetime import date, timedelta
from typing import Any, Optional

import httpx

from app.config import settings
from app.db.session import get_session
from app.repositories.daily_pick_repository import (
    get_recent_daily_picks,
    update_daily_pick_results,
)
from app.repositories.recommendation_repository import (
    get_pending_results,
    get_profit_summary,
    update_recommendation_result,
)
from app.services.daily_pick_service import calculate_pnl, calculate_ticket_result
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service

logger = logging.getLogger(__name__)

# Free football results API (football-data.org free tier)
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/matches"


def _team_matches(search_term: str, team_data: dict[str, Any]) -> bool:
    """Check if search term matches team name, shortName, or tla."""
    search_lower = search_term.lower()
    name = team_data.get("name", "").lower()
    short_name = team_data.get("shortName", "").lower()
    tla = team_data.get("tla", "").lower()

    # Check if search term is in full name or short name
    if search_lower in name or search_lower in short_name:
        return True

    # Check if full name or short name contains search term
    if name in search_lower or short_name in search_lower:
        return True

    # Check TLA match (exact)
    if search_lower == tla:
        return True

    # Check first word match (e.g., "Brighton" matches "Brighton & Hove Albion")
    name_first_word = name.split()[0] if name else ""
    if search_lower == name_first_word or name_first_word == search_lower:
        return True

    return False


async def fetch_match_result(
    home_team: str,
    away_team: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch match result from football-data.org API."""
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

            logger.info(
                f"Searching for {home_team} vs {away_team} on {match_date}, found {len(matches)} matches"
            )

            # Try to find matching match
            for match in matches:
                home_data = match.get("homeTeam", {})
                away_data = match.get("awayTeam", {})

                if _team_matches(home_team, home_data) and _team_matches(away_team, away_data):
                    score = match.get("score", {}).get("fullTime", {})
                    logger.info(
                        f"Found match: {home_data.get('name')} vs {away_data.get('name')} "
                        f"- {score.get('home')}-{score.get('away')} ({match.get('status')})"
                    )
                    return {
                        "home_score": score.get("home"),
                        "away_score": score.get("away"),
                        "status": match.get("status"),
                    }

            logger.warning(f"No match found for {home_team} vs {away_team} on {match_date}")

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


def calculate_profit(outcome: str, stake_ron: float, odds: float) -> float:
    """Calculate profit based on outcome."""
    if outcome == "won":
        return stake_ron * odds - stake_ron
    elif outcome == "lost":
        return -stake_ron
    return 0.0  # void


async def _update_daily_picks_results(
    session: Any,
    results: list[dict[str, Any]],
) -> None:
    """Update daily pick results based on match outcomes."""
    if not results:
        return

    # Build match results lookup: (home_team, away_team) -> {home_score, away_score}
    match_results: dict[tuple[str, str], dict[str, int]] = {}
    for r in results:
        if r.get("home_score") is not None and r.get("away_score") is not None:
            key = (r["home_team"], r["away_team"])
            match_results[key] = {
                "home_score": r["home_score"],
                "away_score": r["away_score"],
            }

    if not match_results:
        logger.info("No match results to update daily picks with")
        return

    # Get recent daily picks that are still pending
    recent_picks = await get_recent_daily_picks(session, limit=7)

    for pick in recent_picks:
        # Skip if already resolved
        if pick.best_bet_result != "pending" and pick.alt_result != "pending":
            continue

        # Parse selections
        best_bet_selections = json.loads(pick.best_bet_selections)
        alt_selections = json.loads(pick.alt_selections)

        # Calculate best bet result
        best_bet_result, _ = calculate_ticket_result(best_bet_selections, match_results)
        best_bet_pnl = calculate_pnl(
            best_bet_result, pick.best_bet_stake, pick.best_bet_odds
        )

        # Calculate alternative result
        alt_result, _ = calculate_ticket_result(alt_selections, match_results)
        alt_pnl = calculate_pnl(alt_result, pick.alt_stake, pick.alt_odds)

        # Update if either ticket has a final result
        if best_bet_result != "pending" or alt_result != "pending":
            await update_daily_pick_results(
                session=session,
                pick_date=pick.date,
                best_bet_result=best_bet_result,
                best_bet_pnl=best_bet_pnl,
                alt_result=alt_result,
                alt_pnl=alt_pnl,
            )
            logger.info(
                f"Updated daily pick for {pick.date}: "
                f"best_bet={best_bet_result} (PnL: {best_bet_pnl:.2f}), "
                f"alt={alt_result} (PnL: {alt_pnl:.2f})"
            )


async def run_results_checker_job() -> None:
    """Run the results checker job."""
    logger.info("Starting results checker job")

    try:
        async with get_session() as session:
            # Get pending recommendations
            pending_recs = await get_pending_results(session)

            if not pending_recs:
                logger.info("No pending recommendations to check")
                return

            logger.info(f"Found {len(pending_recs)} pending recommendations")

            results: list[dict[str, Any]] = []

            # Process each recommendation
            for rec in pending_recs:
                # Fetch match result from API
                match_result = await fetch_match_result(
                    rec.home_team,
                    rec.away_team,
                    rec.date,
                )

                # Add delay to avoid API rate limiting
                await asyncio.sleep(1)

                # Determine outcome
                if match_result and match_result.get("status") == "FINISHED":
                    home_score = match_result.get("home_score")
                    away_score = match_result.get("away_score")
                    outcome = determine_outcome(rec.best_bet, home_score, away_score)
                else:
                    home_score = None
                    away_score = None
                    outcome = "void"

                # Calculate profit
                profit = calculate_profit(outcome, float(rec.stake_ron), float(rec.odds))

                # Update recommendation in database (skip if scores are None)
                if home_score is not None and away_score is not None:
                    await update_recommendation_result(
                        session=session,
                        rec_id=rec.id,
                        home_score=home_score,
                        away_score=away_score,
                        outcome=outcome,
                        profit_ron=profit,
                    )

                logger.info(
                    f"Updated {rec.home_team} vs {rec.away_team}: "
                    f"{home_score}-{away_score}, outcome={outcome}, profit={profit:.2f}"
                )

                # Collect result for Telegram
                results.append(
                    {
                        "outcome": outcome,
                        "home_team": rec.home_team,
                        "away_team": rec.away_team,
                        "home_score": home_score,
                        "away_score": away_score,
                        "best_bet": rec.best_bet,
                        "odds": float(rec.odds),
                        "profit_ron": profit,
                        "edge_percent": float(rec.edge_percent),
                    }
                )

            # Get monthly profit summary
            first_of_month = date.today().replace(day=1)
            summary = await get_profit_summary(session, first_of_month)
            monthly_profit = summary.get("total_profit_ron", 0.0)

            # Update daily picks with results
            await _update_daily_picks_results(session, results)

            # Send Telegram summary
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


async def run_results_checker_job_with_progress(
    job_id: str | None = None,
) -> dict[str, Any]:
    """Run the results checker job with progress updates."""
    from app.services.job_status_service import update_job_progress

    def update_progress(progress: int, message: str) -> None:
        if job_id:
            update_job_progress(job_id, progress, message)

    logger.info("Starting results checker job with progress tracking")
    update_progress(5, "Initializing...")

    try:
        async with get_session() as session:
            # Get pending recommendations
            update_progress(10, "Fetching pending recommendations...")
            pending_recs = await get_pending_results(session)

            if not pending_recs:
                logger.info("No pending recommendations to check")
                update_progress(100, "No pending recommendations")
                return {"checked": 0, "won": 0, "lost": 0, "void": 0}

            total = len(pending_recs)
            logger.info(f"Found {total} pending recommendations")
            update_progress(15, f"Found {total} pending recommendations")

            results: list[dict[str, Any]] = []
            won_count = 0
            lost_count = 0
            void_count = 0

            # Process each recommendation (15% to 80%)
            for i, rec in enumerate(pending_recs):
                progress = 15 + int((i / total) * 65)
                update_progress(progress, f"Checking {rec.home_team} vs {rec.away_team}...")

                # Fetch match result from API
                match_result = await fetch_match_result(
                    rec.home_team,
                    rec.away_team,
                    rec.date,
                )

                # Add delay to avoid API rate limiting
                await asyncio.sleep(1)

                # Determine outcome
                if match_result and match_result.get("status") == "FINISHED":
                    home_score = match_result.get("home_score")
                    away_score = match_result.get("away_score")
                    outcome = determine_outcome(rec.best_bet, home_score, away_score)
                else:
                    home_score = None
                    away_score = None
                    outcome = "void"

                # Track outcome counts
                if outcome == "won":
                    won_count += 1
                elif outcome == "lost":
                    lost_count += 1
                else:
                    void_count += 1

                # Calculate profit
                profit = calculate_profit(outcome, float(rec.stake_ron), float(rec.odds))

                # Update recommendation in database (skip if scores are None)
                if home_score is not None and away_score is not None:
                    await update_recommendation_result(
                        session=session,
                        rec_id=rec.id,
                        home_score=home_score,
                        away_score=away_score,
                        outcome=outcome,
                        profit_ron=profit,
                    )

                logger.info(
                    f"Updated {rec.home_team} vs {rec.away_team}: "
                    f"{home_score}-{away_score}, outcome={outcome}, profit={profit:.2f}"
                )

                # Collect result for Telegram
                results.append(
                    {
                        "outcome": outcome,
                        "home_team": rec.home_team,
                        "away_team": rec.away_team,
                        "home_score": home_score,
                        "away_score": away_score,
                        "best_bet": rec.best_bet,
                        "odds": float(rec.odds),
                        "profit_ron": profit,
                        "edge_percent": float(rec.edge_percent),
                    }
                )

            # Get monthly profit summary
            update_progress(85, "Calculating profit summary...")
            first_of_month = date.today().replace(day=1)
            summary = await get_profit_summary(session, first_of_month)
            monthly_profit = summary.get("total_profit_ron", 0.0)

            # Update daily picks with results
            update_progress(88, "Updating daily pick results...")
            await _update_daily_picks_results(session, results)

            # Send Telegram summary
            update_progress(92, "Sending Telegram notification...")
            if results:
                telegram = get_telegram_service()
                yesterday = date.today() - timedelta(days=1)
                await telegram.send_results_summary(
                    results=results,
                    target_date=yesterday,
                    monthly_profit=monthly_profit,
                )

        update_progress(100, "Results checker completed")
        logger.info("Results checker job completed")

        return {
            "checked": total,
            "won": won_count,
            "lost": lost_count,
            "void": void_count,
        }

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
