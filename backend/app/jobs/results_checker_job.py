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
    void_expired_recommendations,
)
from app.services.daily_pick_service import calculate_pnl, calculate_ticket_result
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service

logger = logging.getLogger(__name__)

# Sofascore API (primary - best coverage, unofficial but widely used)
SOFASCORE_EVENTS_URL = "https://api.sofascore.com/api/v1/sport/football/scheduled-events"
SOFASCORE_TENNIS_URL = "https://api.sofascore.com/api/v1/sport/tennis/scheduled-events"

# Free football results API (football-data.org free tier - limited to major leagues)
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/matches"

# TheSportsDB API (free, covers more leagues including Romanian)
THESPORTSDB_URL = "https://www.thesportsdb.com/api/v1/json/3/eventsday.php"

# ESPN API for tennis results (free, no key required)
ESPN_TENNIS_ATP_URL = "https://site.api.espn.com/apis/site/v2/sports/tennis/atp/scoreboard"
ESPN_TENNIS_WTA_URL = "https://site.api.espn.com/apis/site/v2/sports/tennis/wta/scoreboard"


def _normalize_player_name(name: str) -> str:
    """Normalize player name for matching (handle initials, accents, etc.)."""
    import unicodedata

    # Remove accents
    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))

    # Convert to lowercase and strip
    normalized = normalized.lower().strip()

    # Handle common patterns like "R.Nadal" -> "nadal" or "Rafael Nadal" -> "nadal"
    parts = normalized.replace(".", " ").split()
    # Return last name (usually the most distinctive part)
    return parts[-1] if parts else normalized


def _player_matches(search_term: str, player_name: str) -> bool:
    """Check if search term matches player name."""
    search_normalized = _normalize_player_name(search_term)
    player_normalized = _normalize_player_name(player_name)

    # Check if normalized names match or contain each other
    if search_normalized == player_normalized:
        return True
    if search_normalized in player_normalized or player_normalized in search_normalized:
        return True

    return False


def _normalize_team_name(name: str) -> str:
    """Normalize team name for fuzzy matching."""
    import unicodedata

    # Remove accents
    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))

    # Convert to lowercase and strip
    normalized = normalized.lower().strip()

    # Remove Brazilian state suffixes (e.g., "-RJ", "-SP", "-BA")
    import re

    normalized = re.sub(r"-[a-z]{2}$", "", normalized)

    # Remove common suffixes
    for suffix in [" fc", " sc", " cf", " ac", " fk", " sk", " 1", " ii"]:
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)].strip()

    # Remove common prefixes that add noise
    for prefix in ["club atletico ", "club ", "atletico ", "deportivo ", "real "]:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :].strip()

    return normalized


def _extract_key_words(name: str) -> set[str]:
    """Extract key identifying words from a team name."""
    normalized = _normalize_team_name(name)

    # Common words to filter out (not distinctive)
    noise_words = {
        "de",
        "la",
        "el",
        "los",
        "las",
        "del",
        "santa",
        "san",
        "fe",
        "united",
        "city",
        "town",
        "athletic",
        "sporting",
    }

    words = normalized.split()
    # Keep words that are distinctive (longer than 2 chars and not noise)
    key_words = {w for w in words if len(w) > 2 and w not in noise_words}

    return key_words


def _fuzzy_team_match(search_term: str, team_name: str) -> bool:
    """Check if search term fuzzy matches team name."""
    search_normalized = _normalize_team_name(search_term)
    team_normalized = _normalize_team_name(team_name)

    # Exact match
    if search_normalized == team_normalized:
        return True

    # One contains the other
    if search_normalized in team_normalized or team_normalized in search_normalized:
        return True

    # First word match (e.g., "Petrolul" matches "Petrolul Ploiesti")
    search_first = search_normalized.split()[0] if search_normalized else ""
    team_first = team_normalized.split()[0] if team_normalized else ""
    if search_first and team_first and (search_first == team_first):
        return True

    # Key word overlap (handles "Union de Santa Fe" vs "Union")
    search_keys = _extract_key_words(search_term)
    team_keys = _extract_key_words(team_name)
    if search_keys and team_keys:
        # If any distinctive word matches, consider it a match
        overlap = search_keys & team_keys
        if overlap:
            return True

    return False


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
    """Fetch match result from multiple sources.

    Priority:
    1. Sofascore (best coverage, worldwide)
    2. football-data.org (reliable for major leagues)
    3. TheSportsDB (fallback)
    """
    # Try Sofascore first (best coverage)
    result = await _fetch_match_result_sofascore(home_team, away_team, match_date)
    if result:
        return result

    # Fallback to football-data.org (major leagues)
    result = await _fetch_match_result_footballdata(home_team, away_team, match_date)
    if result:
        return result

    # Final fallback to TheSportsDB
    result = await _fetch_match_result_thesportsdb(home_team, away_team, match_date)
    if result:
        return result

    logger.warning(f"No match found for {home_team} vs {away_team} around {match_date}")
    return None


async def _fetch_match_result_sofascore(
    home_team: str,
    away_team: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch match result from Sofascore API (best coverage)."""
    # Try multiple dates to handle timezone issues
    dates_to_try = [
        match_date,
        match_date - timedelta(days=1),
        match_date + timedelta(days=1),
    ]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        for try_date in dates_to_try:
            try:
                date_str = try_date.strftime("%Y-%m-%d")
                response = await client.get(f"{SOFASCORE_EVENTS_URL}/{date_str}")

                if response.status_code != 200:
                    logger.debug(f"Sofascore returned {response.status_code} for {date_str}")
                    continue

                data = response.json()
                events = data.get("events", [])

                logger.info(
                    f"Sofascore: searching {home_team} vs {away_team} on {date_str}, "
                    f"found {len(events)} events"
                )

                for event in events:
                    event_home = event.get("homeTeam", {}).get("name", "")
                    event_away = event.get("awayTeam", {}).get("name", "")

                    # Check if teams match
                    if _fuzzy_team_match(home_team, event_home) and _fuzzy_team_match(
                        away_team, event_away
                    ):
                        status = event.get("status", {})
                        status_type = status.get("type", "")

                        # Check if match is finished
                        if status_type != "finished":
                            logger.debug(
                                f"Match found but not finished: {event_home} vs {event_away} "
                                f"({status_type})"
                            )
                            continue

                        home_score = event.get("homeScore", {}).get("current")
                        away_score = event.get("awayScore", {}).get("current")

                        if home_score is not None and away_score is not None:
                            logger.info(
                                f"Sofascore: found {event_home} vs {event_away} "
                                f"- {home_score}-{away_score}"
                            )
                            return {
                                "home_score": int(home_score),
                                "away_score": int(away_score),
                                "status": "FINISHED",
                            }

            except Exception as e:
                logger.debug(f"Sofascore error for {try_date}: {e}")
                continue

    logger.debug(f"Sofascore: no match found for {home_team} vs {away_team}")
    return None


async def _fetch_match_result_footballdata(
    home_team: str,
    away_team: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch match result from football-data.org API (major leagues only)."""
    # Search range: day before to day after (handles timezone issues)
    date_from = match_date - timedelta(days=1)
    date_to = match_date + timedelta(days=1)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            headers: dict[str, str] = {}
            if hasattr(settings, "football_data_api_key") and settings.football_data_api_key:
                headers["X-Auth-Token"] = settings.football_data_api_key

            response = await client.get(
                FOOTBALL_DATA_URL,
                params={
                    "dateFrom": date_from.isoformat(),
                    "dateTo": date_to.isoformat(),
                },
                headers=headers,
            )

            if response.status_code != 200:
                logger.debug(f"Football-data.org returned {response.status_code}")
                return None

            data = response.json()
            matches = data.get("matches", [])

            logger.debug(
                f"Football-data.org: found {len(matches)} matches for {date_from} to {date_to}"
            )

            for match in matches:
                home_data = match.get("homeTeam", {})
                away_data = match.get("awayTeam", {})

                if _team_matches(home_team, home_data) and _team_matches(away_team, away_data):
                    score = match.get("score", {}).get("fullTime", {})
                    if match.get("status") == "FINISHED":
                        logger.info(
                            f"Football-data.org: found {home_data.get('name')} vs "
                            f"{away_data.get('name')} - {score.get('home')}-{score.get('away')}"
                        )
                        return {
                            "home_score": score.get("home"),
                            "away_score": score.get("away"),
                            "status": "FINISHED",
                        }

    except Exception as e:
        logger.debug(f"Football-data.org error: {e}")

    return None


async def _fetch_match_result_thesportsdb(
    home_team: str,
    away_team: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch match result from TheSportsDB API (fallback for leagues not in football-data.org)."""
    # Try multiple dates
    dates_to_try = [
        match_date,
        match_date - timedelta(days=1),
        match_date + timedelta(days=1),
    ]

    async with httpx.AsyncClient(timeout=10.0) as client:
        for try_date in dates_to_try:
            try:
                response = await client.get(
                    THESPORTSDB_URL,
                    params={
                        "d": try_date.strftime("%Y-%m-%d"),
                        "s": "Soccer",
                    },
                )

                if response.status_code != 200:
                    continue

                data = response.json()
                events = data.get("events") or []

                for event in events:
                    event_home = event.get("strHomeTeam", "")
                    event_away = event.get("strAwayTeam", "")

                    # Check if teams match
                    home_matches = (
                        home_team.lower() in event_home.lower()
                        or event_home.lower() in home_team.lower()
                    )
                    away_matches = (
                        away_team.lower() in event_away.lower()
                        or event_away.lower() in away_team.lower()
                    )

                    if home_matches and away_matches:
                        home_score = event.get("intHomeScore")
                        away_score = event.get("intAwayScore")

                        # Check if match is finished (has scores)
                        if home_score is not None and away_score is not None:
                            logger.info(
                                f"Found match in TheSportsDB: {event_home} vs {event_away} "
                                f"- {home_score}-{away_score}"
                            )
                            return {
                                "home_score": int(home_score),
                                "away_score": int(away_score),
                                "status": "FINISHED",
                            }

            except Exception as e:
                logger.error(f"Error fetching from TheSportsDB for {try_date}: {e}")
                continue

    return None


async def fetch_tennis_result(
    player1: str,
    player2: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch tennis match result from multiple sources.

    Priority:
    1. Sofascore (best coverage)
    2. ESPN API (fallback)
    """
    # Try Sofascore first
    result = await _fetch_tennis_result_sofascore(player1, player2, match_date)
    if result:
        return result

    # Fallback to ESPN
    dates_to_try = [
        match_date,
        match_date - timedelta(days=1),
        match_date + timedelta(days=1),
    ]

    for try_date in dates_to_try:
        result = await _fetch_tennis_result_espn(player1, player2, try_date)
        if result:
            return result

    logger.warning(f"No tennis match found for {player1} vs {player2} around {match_date}")
    return None


async def _fetch_tennis_result_sofascore(
    player1: str,
    player2: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch tennis result from Sofascore API."""
    dates_to_try = [
        match_date,
        match_date - timedelta(days=1),
        match_date + timedelta(days=1),
    ]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        for try_date in dates_to_try:
            try:
                date_str = try_date.strftime("%Y-%m-%d")
                response = await client.get(f"{SOFASCORE_TENNIS_URL}/{date_str}")

                if response.status_code != 200:
                    continue

                data = response.json()
                events = data.get("events", [])

                for event in events:
                    event_p1 = event.get("homeTeam", {}).get("name", "")
                    event_p2 = event.get("awayTeam", {}).get("name", "")

                    # Check if players match (in either order)
                    match_order1 = _player_matches(player1, event_p1) and _player_matches(
                        player2, event_p2
                    )
                    match_order2 = _player_matches(player1, event_p2) and _player_matches(
                        player2, event_p1
                    )

                    if not (match_order1 or match_order2):
                        continue

                    status = event.get("status", {})
                    if status.get("type") != "finished":
                        continue

                    # Get set scores
                    home_score = event.get("homeScore", {})
                    away_score = event.get("awayScore", {})

                    p1_sets = home_score.get("current", 0)
                    p2_sets = away_score.get("current", 0)

                    # Swap if player order was reversed
                    if match_order2:
                        p1_sets, p2_sets = p2_sets, p1_sets

                    logger.info(
                        f"Sofascore tennis: found {event_p1} vs {event_p2} - {p1_sets}-{p2_sets}"
                    )

                    return {
                        "home_score": int(p1_sets),
                        "away_score": int(p2_sets),
                        "status": "FINISHED",
                    }

            except Exception as e:
                logger.debug(f"Sofascore tennis error for {try_date}: {e}")
                continue

    return None


async def _fetch_tennis_result_espn(
    player1: str,
    player2: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch tennis result from ESPN API (fallback)."""
    return await _fetch_tennis_result_for_date(player1, player2, match_date)


async def _fetch_tennis_result_for_date(
    player1: str,
    player2: str,
    match_date: date,
) -> Optional[dict[str, Any]]:
    """Fetch tennis match result for a specific date."""
    date_str = match_date.strftime("%Y%m%d")

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Try both ATP and WTA endpoints
        for tour_url in [ESPN_TENNIS_ATP_URL, ESPN_TENNIS_WTA_URL]:
            try:
                response = await client.get(
                    tour_url,
                    params={"dates": date_str},
                )

                if response.status_code != 200:
                    logger.warning(f"ESPN API returned {response.status_code} for {tour_url}")
                    continue

                data = response.json()
                events = data.get("events") or []

                # ESPN tennis has nested structure: events -> groupings -> competitions
                all_competitions: list[dict[str, Any]] = []
                for event in events:
                    # Check groupings (contains men's/women's singles, doubles, etc.)
                    groupings = event.get("groupings") or []
                    for grouping in groupings:
                        competitions = grouping.get("competitions") or []
                        all_competitions.extend(competitions)

                    # Also check direct competitions (some events use this)
                    direct_comps = event.get("competitions") or []
                    all_competitions.extend(direct_comps)

                logger.info(
                    f"Searching for {player1} vs {player2} on {match_date}, "
                    f"found {len(all_competitions)} competitions from ESPN"
                )

                # Try to find matching match
                for competition in all_competitions:
                    competitors = competition.get("competitors", [])
                    if len(competitors) < 2:
                        continue

                    # Get player names from athletes
                    p1_data = competitors[0]
                    p2_data = competitors[1]

                    p1_athlete = p1_data.get("athlete", {})
                    p2_athlete = p2_data.get("athlete", {})

                    p1_name = p1_athlete.get("displayName") or p1_athlete.get("name", "")
                    p2_name = p2_athlete.get("displayName") or p2_athlete.get("name", "")

                    # Check if players match (in either order)
                    players_match_order1 = _player_matches(player1, p1_name) and _player_matches(
                        player2, p2_name
                    )
                    players_match_order2 = _player_matches(player1, p2_name) and _player_matches(
                        player2, p1_name
                    )

                    if not (players_match_order1 or players_match_order2):
                        continue

                    # Check if match is finished
                    status = competition.get("status", {}).get("type", {})
                    status_name = status.get("name", "").upper()
                    if "FINAL" not in status_name and "FINISHED" not in status_name:
                        logger.info(f"Match found but not finished: {status_name}")
                        continue

                    # Determine winner from winner flag
                    p1_won = p1_data.get("winner", False)
                    p2_won = p2_data.get("winner", False)

                    # Count sets from linescores
                    p1_linescores = p1_data.get("linescores", [])
                    p2_linescores = p2_data.get("linescores", [])

                    p1_sets = sum(1 for ls in p1_linescores if ls.get("winner", False))
                    p2_sets = sum(1 for ls in p2_linescores if ls.get("winner", False))

                    # If no linescores, use winner flag (2-0 or 2-1 assumption)
                    if p1_sets == 0 and p2_sets == 0:
                        if p1_won:
                            p1_sets, p2_sets = 2, 0
                        elif p2_won:
                            p1_sets, p2_sets = 0, 2

                    # Swap if player order was reversed
                    if players_match_order2:
                        p1_sets, p2_sets = p2_sets, p1_sets

                    logger.info(
                        f"Found tennis match: {p1_name} vs {p2_name} " f"- {p1_sets}-{p2_sets} sets"
                    )

                    return {
                        "home_score": p1_sets,
                        "away_score": p2_sets,
                        "status": "FINISHED",
                    }

            except Exception as e:
                logger.error(f"Error fetching tennis result from {tour_url}: {e}")
                continue

    return None


def determine_outcome(
    best_bet: str,
    home_score: Optional[int],
    away_score: Optional[int],
) -> str:
    """Determine if the bet won or lost.

    Supports both football (Home/Away/Draw) and tennis (Player 1/Player 2) bet codes.
    """
    if home_score is None or away_score is None:
        return "void"

    # Normalize bet code for comparison
    bet_normalized = best_bet.lower().strip()

    # Home win / Player 1 win
    if bet_normalized in ("home", "player 1", "1"):
        return "won" if home_score > away_score else "lost"
    # Away win / Player 2 win
    elif bet_normalized in ("away", "player 2", "2"):
        return "won" if away_score > home_score else "lost"
    # Draw (football only)
    elif bet_normalized in ("draw", "x"):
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

        try:
            # Parse selections
            best_bet_selections = json.loads(pick.best_bet_selections)
            alt_selections = json.loads(pick.alt_selections)

            # Determine ticket types based on selection count
            alt_ticket_type = "system" if len(alt_selections) == 5 else "accumulator"

            # Calculate best bet result (always accumulator)
            best_bet_result, best_bet_legs_won = calculate_ticket_result(
                best_bet_selections, match_results, ticket_type="accumulator"
            )
            best_bet_pnl = calculate_pnl(
                best_bet_result,
                pick.best_bet_stake,
                pick.best_bet_odds,
                ticket_type="accumulator",
                legs_won=best_bet_legs_won,
                selections=best_bet_selections,
            )

            # Calculate alternative result (may be system or accumulator)
            alt_result, alt_legs_won = calculate_ticket_result(
                alt_selections, match_results, ticket_type=alt_ticket_type
            )
            alt_pnl = calculate_pnl(
                alt_result,
                pick.alt_stake,
                pick.alt_odds,
                ticket_type=alt_ticket_type,
                legs_won=alt_legs_won,
                selections=alt_selections,
            )

            # For system bets: mark as "partial" if some legs won but PNL is negative
            if alt_ticket_type == "system" and alt_result == "won" and alt_pnl < 0:
                alt_result = "partial"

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
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse selections JSON for pick {pick.date}: {e}")
            continue
        except Exception as e:
            logger.error(f"Failed to process pick {pick.date}: {e}")
            continue


async def _check_daily_picks_directly(session: Any) -> list[dict[str, Any]]:
    """Check daily picks directly by fetching results for their selections.

    This is needed when recommendations table is empty but daily_picks has entries.
    Returns list of results collected from checking daily pick selections.
    """
    results: list[dict[str, Any]] = []

    # Get recent pending daily picks
    recent_picks = await get_recent_daily_picks(session, limit=7)
    pending_picks = [p for p in recent_picks if p.best_bet_result == "pending"]

    if not pending_picks:
        logger.info("No pending daily picks to check")
        return results

    logger.info(f"Found {len(pending_picks)} pending daily picks to check directly")

    # Collect all selections with their details, keyed by match
    # Structure: {(home, away): {selection_details, pick_date}}
    selections_by_match: dict[tuple[str, str], dict[str, Any]] = {}

    for pick in pending_picks:
        try:
            best_bet_selections = json.loads(pick.best_bet_selections)
            alt_selections = json.loads(pick.alt_selections)
            all_selections = best_bet_selections + alt_selections

            for sel in all_selections:
                home = sel.get("home_team", "")
                away = sel.get("away_team", "")
                if home and away:
                    key = (home, away)
                    # Keep first occurrence (avoid duplicates from best_bet + alt)
                    if key not in selections_by_match:
                        selections_by_match[key] = {
                            "selection": sel,
                            "pick_date": pick.date,
                        }
        except json.JSONDecodeError:
            continue

    logger.info(f"Checking {len(selections_by_match)} unique matches from daily picks")

    # Fetch results for each unique match and include selection details
    for (home_team, away_team), sel_data in selections_by_match.items():
        selection = sel_data["selection"]
        pick_date = sel_data["pick_date"]

        match_result = await fetch_match_result(home_team, away_team, pick_date)

        if match_result and match_result.get("status") == "FINISHED":
            home_score = match_result.get("home_score")
            away_score = match_result.get("away_score")

            # Get bet details from selection
            best_bet = selection.get("best_bet", selection.get("bet_code", ""))
            odds = selection.get("odds", 1.0)
            edge_percent = selection.get("edge_percent", 0.0)

            # Determine outcome
            outcome = determine_outcome(best_bet, home_score, away_score)

            # Calculate profit (using default stake of 10 RON for display)
            stake = 10.0
            profit = calculate_profit(outcome, stake, odds)

            results.append(
                {
                    "home_team": home_team,
                    "away_team": away_team,
                    "home_score": home_score,
                    "away_score": away_score,
                    "best_bet": best_bet,
                    "odds": odds,
                    "edge_percent": edge_percent,
                    "outcome": outcome,
                    "profit_ron": profit,
                }
            )
            logger.info(
                f"Fetched result for {home_team} vs {away_team}: "
                f"{home_score}-{away_score}, bet={best_bet}, outcome={outcome}"
            )

        # Rate limit
        await asyncio.sleep(1)

    return results


async def run_results_checker_job() -> None:
    """Run the results checker job."""
    logger.info("Starting results checker job")

    try:
        async with get_session() as session:
            # Get pending recommendations
            pending_recs = await get_pending_results(session)
            results: list[dict[str, Any]] = []

            if not pending_recs:
                logger.info("No pending recommendations, checking daily picks directly")
                # Still check daily picks even without recommendations
                results = await _check_daily_picks_directly(session)

                if results:
                    # Update daily picks with collected results
                    await _update_daily_picks_results(session, results)

                    # Send Telegram notification
                    telegram = get_telegram_service()
                    yesterday = date.today() - timedelta(days=1)
                    first_of_month = date.today().replace(day=1)
                    summary = await get_profit_summary(session, first_of_month)
                    monthly_profit = summary.get("total_profit_ron", 0.0)
                    await telegram.send_results_summary(
                        results=results,
                        target_date=yesterday,
                        monthly_profit=monthly_profit,
                    )

                logger.info("Results checker job completed (daily picks only)")
                return

            logger.info(f"Found {len(pending_recs)} pending recommendations")

            # Process each recommendation
            for rec in pending_recs:
                # Fetch match result from API - use kickoff date, not recommendation date
                match_date = rec.kickoff.date() if rec.kickoff else rec.date
                match_result = await fetch_match_result(
                    rec.home_team,
                    rec.away_team,
                    match_date,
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

            # Void any expired recommendations that couldn't get results
            voided_recs = await void_expired_recommendations(session)
            if voided_recs:
                logger.info(f"Voided {len(voided_recs)} expired picks that couldn't get results")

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

            results: list[dict[str, Any]] = []
            won_count = 0
            lost_count = 0
            void_count = 0

            if not pending_recs:
                logger.info("No pending recommendations, checking daily picks directly")
                update_progress(15, "Checking daily picks...")

                # Check daily picks directly
                results = await _check_daily_picks_directly(session)

                if results:
                    # Count outcomes
                    for r in results:
                        outcome = r.get("outcome", "void")
                        if outcome == "won":
                            won_count += 1
                        elif outcome == "lost":
                            lost_count += 1
                        else:
                            void_count += 1

                    # Update daily picks with collected results
                    update_progress(70, "Updating daily picks...")
                    await _update_daily_picks_results(session, results)

                    # Send Telegram notification
                    update_progress(85, "Sending notification...")
                    telegram = get_telegram_service()
                    yesterday = date.today() - timedelta(days=1)
                    first_of_month = date.today().replace(day=1)
                    summary = await get_profit_summary(session, first_of_month)
                    monthly_profit = summary.get("total_profit_ron", 0.0)
                    await telegram.send_results_summary(
                        results=results,
                        target_date=yesterday,
                        monthly_profit=monthly_profit,
                    )

                update_progress(100, f"Completed: {len(results)} results checked")
                return {
                    "checked": len(results),
                    "won": won_count,
                    "lost": lost_count,
                    "void": void_count,
                }

            total = len(pending_recs)
            logger.info(f"Found {total} pending recommendations")
            update_progress(15, f"Found {total} pending recommendations")

            # Process each recommendation (15% to 80%)
            for i, rec in enumerate(pending_recs):
                progress = 15 + int((i / total) * 65)
                update_progress(progress, f"Checking {rec.home_team} vs {rec.away_team}...")

                # Fetch match result from API - use kickoff date, not recommendation date
                match_date = rec.kickoff.date() if rec.kickoff else rec.date
                match_result = await fetch_match_result(
                    rec.home_team,
                    rec.away_team,
                    match_date,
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

            # Void any expired recommendations that couldn't get results
            update_progress(82, "Voiding expired picks...")
            voided_recs = await void_expired_recommendations(session)
            if voided_recs:
                void_count += len(voided_recs)
                logger.info(f"Voided {len(voided_recs)} expired picks that couldn't get results")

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
