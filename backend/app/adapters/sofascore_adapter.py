"""
SofaScore adapter for fetching match data with correct leagues.

SofaScore provides accurate match metadata (teams, leagues, kickoff times)
but does NOT provide odds. Odds must come from a separate source (Superbet).

Includes fallback chain:
1. SofaScore (primary - best coverage)
2. TheSportsDB (fallback - free, covers Romanian leagues)
3. ESPN API (fallback - free, major leagues + tennis)
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional, cast

import httpx

from app.utils.retry import RetryExhaustedError, async_retry

logger = logging.getLogger(__name__)

# Track which source was used (for logging/debugging)
_last_source_used: str = "none"

# SofaScore API endpoints
SOFASCORE_BASE_URL = "https://api.sofascore.com/api/v1"
SOFASCORE_FOOTBALL_EVENTS = f"{SOFASCORE_BASE_URL}/sport/football/scheduled-events"
SOFASCORE_TENNIS_EVENTS = f"{SOFASCORE_BASE_URL}/sport/tennis/scheduled-events"

# TheSportsDB API (free, covers many leagues including Romanian)
THESPORTSDB_URL = "https://www.thesportsdb.com/api/v1/json/3/eventsday.php"
THESPORTSDB_NEXT_URL = "https://www.thesportsdb.com/api/v1/json/3/eventsnextleague.php"

# ESPN API endpoints (free, no key required)
ESPN_SOCCER_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard"
ESPN_TENNIS_ATP = "https://site.api.espn.com/apis/site/v2/sports/tennis/atp/scoreboard"
ESPN_TENNIS_WTA = "https://site.api.espn.com/apis/site/v2/sports/tennis/wta/scoreboard"

# ESPN league IDs for major soccer leagues
ESPN_SOCCER_LEAGUES = [
    "eng.1",  # Premier League
    "esp.1",  # La Liga
    "ita.1",  # Serie A
    "ger.1",  # Bundesliga
    "fra.1",  # Ligue 1
    "uefa.champions",  # Champions League
    "uefa.europa",  # Europa League
    "rom.1",  # Romanian Liga 1
]

# Default headers to avoid being blocked
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}

# Rate limiting
_last_request_time: Optional[datetime] = None
_request_lock = asyncio.Lock()
MIN_REQUEST_INTERVAL = 1.0  # seconds between requests


async def _rate_limited_request(
    client: httpx.AsyncClient,
    url: str,
    params: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Make a rate-limited request to SofaScore API with retry."""
    global _last_request_time

    async def _do_request() -> dict[str, Any]:
        global _last_request_time

        async with _request_lock:
            if _last_request_time:
                elapsed = (datetime.now(timezone.utc) - _last_request_time).total_seconds()
                if elapsed < MIN_REQUEST_INTERVAL:
                    await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)

            response = await client.get(url, params=params)
            _last_request_time = datetime.now(timezone.utc)

            if response.status_code == 200:
                result: dict[str, Any] = response.json()
                return result
            elif response.status_code == 429:
                raise Exception("Rate limited")
            else:
                raise Exception(f"HTTP {response.status_code}")

    try:
        result = await async_retry(
            _do_request,
            max_attempts=3,
            base_delay=2.0,
            max_delay=30.0,
        )
        return cast(dict[str, Any], result)
    except RetryExhaustedError:
        logger.warning(f"Request failed after retries: {url}")
        return None
    except Exception as e:
        logger.error(f"Request error: {e}")
        return None


def _normalize_team_name(name: str) -> str:
    """Normalize team name for matching."""
    import unicodedata

    # Remove accents
    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))

    # Convert to lowercase and strip
    return normalized.lower().strip()


def _extract_league_name(event: dict[str, Any]) -> str:
    """Extract league name from SofaScore event."""
    tournament = event.get("tournament", {})
    category = tournament.get("category", {})

    tournament_name = tournament.get("name", "Unknown")
    country = category.get("name", "")

    if country and tournament_name:
        return f"{country} - {tournament_name}"
    return str(tournament_name)


def _parse_kickoff(event: dict[str, Any]) -> str:
    """Parse kickoff time from SofaScore event."""
    start_timestamp = event.get("startTimestamp")
    if start_timestamp:
        # Convert Unix timestamp to ISO format
        dt = datetime.fromtimestamp(start_timestamp, tz=timezone.utc)
        return dt.isoformat()

    # Fallback
    return datetime.now(timezone.utc).isoformat()


def _get_match_status(event: dict[str, Any]) -> str:
    """Get match status from SofaScore event."""
    status = event.get("status", {})
    status_type = status.get("type", "").lower()

    if status_type == "finished":
        return "finished"
    elif status_type == "inprogress":
        return "live"
    elif status_type == "notstarted":
        return "scheduled"
    elif status_type in ("canceled", "cancelled"):
        return "canceled"
    elif status_type == "postponed":
        return "postponed"

    return "scheduled"


async def fetch_football_matches(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch football matches from SofaScore.

    Args:
        target_date: Starting date (defaults to today)
        days_ahead: Number of days to fetch (default 3)

    Returns:
        List of match dictionaries with SofaScore data
    """
    if target_date is None:
        target_date = date.today()

    matches: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS) as client:
        for day_offset in range(days_ahead):
            fetch_date = target_date + timedelta(days=day_offset)
            date_str = fetch_date.strftime("%Y-%m-%d")

            logger.info(f"Fetching SofaScore football matches for {date_str}")

            data = await _rate_limited_request(
                client,
                f"{SOFASCORE_FOOTBALL_EVENTS}/{date_str}",
            )

            if not data:
                continue

            events = data.get("events", [])
            logger.info(f"SofaScore returned {len(events)} football events for {date_str}")

            for event in events:
                event_id = event.get("id")
                if not event_id or event_id in seen_ids:
                    continue
                seen_ids.add(event_id)

                home_team = event.get("homeTeam", {})
                away_team = event.get("awayTeam", {})

                match_data = {
                    "sofascore_id": event_id,
                    "home_team": home_team.get("name", "Unknown"),
                    "away_team": away_team.get("name", "Unknown"),
                    "home_team_id": home_team.get("id"),
                    "away_team_id": away_team.get("id"),
                    "league": _extract_league_name(event),
                    "kickoff": _parse_kickoff(event),
                    "status": _get_match_status(event),
                    "sport": "football",
                    # Normalized names for matching with Superbet
                    "home_team_normalized": _normalize_team_name(home_team.get("name", "")),
                    "away_team_normalized": _normalize_team_name(away_team.get("name", "")),
                }

                # Include scores if available (for completed matches)
                home_score = event.get("homeScore", {})
                away_score = event.get("awayScore", {})
                if home_score.get("current") is not None:
                    match_data["home_score"] = home_score.get("current")
                if away_score.get("current") is not None:
                    match_data["away_score"] = away_score.get("current")

                matches.append(match_data)

    logger.info(f"Fetched {len(matches)} total football matches from SofaScore")
    return matches


async def fetch_tennis_matches(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch tennis matches from SofaScore.

    Args:
        target_date: Starting date (defaults to today)
        days_ahead: Number of days to fetch (default 3)

    Returns:
        List of match dictionaries with SofaScore data
    """
    if target_date is None:
        target_date = date.today()

    matches: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS) as client:
        for day_offset in range(days_ahead):
            fetch_date = target_date + timedelta(days=day_offset)
            date_str = fetch_date.strftime("%Y-%m-%d")

            logger.info(f"Fetching SofaScore tennis matches for {date_str}")

            data = await _rate_limited_request(
                client,
                f"{SOFASCORE_TENNIS_EVENTS}/{date_str}",
            )

            if not data:
                continue

            events = data.get("events", [])
            logger.info(f"SofaScore returned {len(events)} tennis events for {date_str}")

            for event in events:
                event_id = event.get("id")
                if not event_id or event_id in seen_ids:
                    continue
                seen_ids.add(event_id)

                home_team = event.get("homeTeam", {})
                away_team = event.get("awayTeam", {})

                match_data = {
                    "sofascore_id": event_id,
                    "player1": home_team.get("name", "Unknown"),
                    "player2": away_team.get("name", "Unknown"),
                    "player1_id": home_team.get("id"),
                    "player2_id": away_team.get("id"),
                    "tournament": _extract_league_name(event),
                    "kickoff": _parse_kickoff(event),
                    "status": _get_match_status(event),
                    "sport": "tennis",
                    # Normalized names for matching with Superbet
                    "player1_normalized": _normalize_team_name(home_team.get("name", "")),
                    "player2_normalized": _normalize_team_name(away_team.get("name", "")),
                }

                # Include scores if available
                home_score = event.get("homeScore", {})
                away_score = event.get("awayScore", {})
                if home_score.get("current") is not None:
                    match_data["player1_sets"] = home_score.get("current")
                if away_score.get("current") is not None:
                    match_data["player2_sets"] = away_score.get("current")

                matches.append(match_data)

    logger.info(f"Fetched {len(matches)} total tennis matches from SofaScore")
    return matches


async def _fetch_football_thesportsdb(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch football matches from TheSportsDB (fallback).

    TheSportsDB is free and covers many leagues including Romanian Liga 1.
    """
    if target_date is None:
        target_date = date.today()

    matches: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS) as client:
        for day_offset in range(days_ahead):
            fetch_date = target_date + timedelta(days=day_offset)
            date_str = fetch_date.strftime("%Y-%m-%d")

            try:
                response = await client.get(
                    THESPORTSDB_URL,
                    params={"d": date_str, "s": "Soccer"},
                )

                if response.status_code != 200:
                    logger.debug(f"TheSportsDB returned {response.status_code} for {date_str}")
                    continue

                data = response.json()
                events = data.get("events") or []

                logger.info(f"TheSportsDB returned {len(events)} soccer events for {date_str}")

                for event in events:
                    event_id = event.get("idEvent")
                    if not event_id or event_id in seen_ids:
                        continue
                    seen_ids.add(event_id)

                    # Parse kickoff time
                    event_date = event.get("dateEvent", "")
                    event_time = event.get("strTime", "00:00:00")
                    try:
                        kickoff_str = f"{event_date}T{event_time}Z"
                        kickoff_dt = datetime.fromisoformat(kickoff_str.replace("Z", "+00:00"))
                        kickoff = kickoff_dt.isoformat()
                    except (ValueError, TypeError) as e:
                        logger.debug(f"Failed to parse kickoff time: {e}")
                        kickoff = datetime.now(timezone.utc).isoformat()

                    # Determine status
                    status = "scheduled"
                    if event.get("intHomeScore") is not None:
                        status = "finished"
                    elif event.get("strStatus") == "Match Finished":
                        status = "finished"

                    league_name = event.get("strLeague", "Unknown")
                    country = event.get("strCountry", "")
                    league = f"{country} - {league_name}" if country else league_name

                    # Use thesportsdb_id as sofascore_id for merge compatibility
                    match_data = {
                        "sofascore_id": int(event_id),  # Used as match_id by merger
                        "thesportsdb_id": event_id,
                        "home_team": event.get("strHomeTeam", "Unknown"),
                        "away_team": event.get("strAwayTeam", "Unknown"),
                        "league": league,
                        "kickoff": kickoff,
                        "status": status,
                        "sport": "football",
                        "home_team_normalized": _normalize_team_name(event.get("strHomeTeam", "")),
                        "away_team_normalized": _normalize_team_name(event.get("strAwayTeam", "")),
                    }

                    # Include scores if available
                    if event.get("intHomeScore") is not None:
                        match_data["home_score"] = int(event.get("intHomeScore"))
                    if event.get("intAwayScore") is not None:
                        match_data["away_score"] = int(event.get("intAwayScore"))

                    matches.append(match_data)

            except Exception as e:
                logger.error(f"TheSportsDB error for {date_str}: {e}")
                continue

    logger.info(f"Fetched {len(matches)} total football matches from TheSportsDB")
    return matches


async def _fetch_football_espn(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch football matches from ESPN API (fallback).

    ESPN covers major leagues but has good data quality.
    """
    if target_date is None:
        target_date = date.today()

    matches: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS) as client:
        for league_id in ESPN_SOCCER_LEAGUES:
            try:
                url = ESPN_SOCCER_SCOREBOARD.format(league=league_id)
                response = await client.get(url)

                if response.status_code != 200:
                    logger.debug(f"ESPN returned {response.status_code} for {league_id}")
                    continue

                data = response.json()
                events = data.get("events", [])

                for event in events:
                    event_id = event.get("id")
                    if not event_id or event_id in seen_ids:
                        continue
                    seen_ids.add(event_id)

                    # Parse event date and check if within range
                    event_date_str = event.get("date", "")
                    try:
                        event_dt = datetime.fromisoformat(event_date_str.replace("Z", "+00:00"))
                        event_date = event_dt.date()
                        if event_date < target_date or event_date > target_date + timedelta(
                            days=days_ahead
                        ):
                            continue
                        kickoff = event_dt.isoformat()
                    except (ValueError, TypeError, AttributeError) as e:
                        logger.debug(f"Failed to parse ESPN event date: {e}")
                        kickoff = datetime.now(timezone.utc).isoformat()

                    # Get team names
                    competitions = event.get("competitions", [])
                    if not competitions:
                        continue

                    competition = competitions[0]
                    competitors = competition.get("competitors", [])
                    if len(competitors) < 2:
                        continue

                    # Find home and away teams
                    home_team = None
                    away_team = None
                    home_score = None
                    away_score = None
                    for comp in competitors:
                        team_name = comp.get("team", {}).get("displayName", "Unknown")
                        score = comp.get("score")
                        if comp.get("homeAway") == "home":
                            home_team = team_name
                            home_score = score
                        else:
                            away_team = team_name
                            away_score = score

                    if not home_team or not away_team:
                        continue

                    # Determine status
                    status_data = competition.get("status", {}).get("type", {})
                    status_name = status_data.get("name", "").lower()
                    if status_name == "final":
                        status = "finished"
                    elif status_name in ("in_progress", "halftime"):
                        status = "live"
                    else:
                        status = "scheduled"

                    # Get league name
                    league = data.get("leagues", [{}])[0].get("name", league_id)

                    # Use espn_id as sofascore_id for merge compatibility
                    match_data = {
                        "sofascore_id": int(event_id),  # Used as match_id by merger
                        "espn_id": event_id,
                        "home_team": home_team,
                        "away_team": away_team,
                        "league": league,
                        "kickoff": kickoff,
                        "status": status,
                        "sport": "football",
                        "home_team_normalized": _normalize_team_name(home_team),
                        "away_team_normalized": _normalize_team_name(away_team),
                    }

                    if home_score is not None:
                        try:
                            match_data["home_score"] = int(home_score)
                        except (ValueError, TypeError):
                            pass
                    if away_score is not None:
                        try:
                            match_data["away_score"] = int(away_score)
                        except (ValueError, TypeError):
                            pass

                    matches.append(match_data)

            except Exception as e:
                logger.error(f"ESPN error for league {league_id}: {e}")
                continue

    logger.info(f"Fetched {len(matches)} total football matches from ESPN")
    return matches


async def _fetch_tennis_espn(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch tennis matches from ESPN API (fallback).
    """
    if target_date is None:
        target_date = date.today()

    matches: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    async with httpx.AsyncClient(timeout=15.0, headers=DEFAULT_HEADERS) as client:
        for url in [ESPN_TENNIS_ATP, ESPN_TENNIS_WTA]:
            try:
                response = await client.get(url)

                if response.status_code != 200:
                    logger.debug(f"ESPN Tennis returned {response.status_code}")
                    continue

                data = response.json()
                events = data.get("events", [])

                for event in events:
                    event_id = event.get("id")
                    if not event_id or event_id in seen_ids:
                        continue
                    seen_ids.add(event_id)

                    # Parse event date
                    event_date_str = event.get("date", "")
                    try:
                        event_dt = datetime.fromisoformat(event_date_str.replace("Z", "+00:00"))
                        event_date = event_dt.date()
                        if event_date < target_date or event_date > target_date + timedelta(
                            days=days_ahead
                        ):
                            continue
                        kickoff = event_dt.isoformat()
                    except (ValueError, TypeError, AttributeError) as e:
                        logger.debug(f"Failed to parse ESPN tennis event date: {e}")
                        kickoff = datetime.now(timezone.utc).isoformat()

                    # Get player names
                    competitions = event.get("competitions", [])
                    if not competitions:
                        continue

                    competition = competitions[0]
                    competitors = competition.get("competitors", [])
                    if len(competitors) < 2:
                        continue

                    player1 = competitors[0].get("athlete", {}).get("displayName", "Unknown")
                    player2 = competitors[1].get("athlete", {}).get("displayName", "Unknown")

                    # Fallback to team name if no athlete
                    if player1 == "Unknown":
                        player1 = competitors[0].get("team", {}).get("displayName", "Unknown")
                    if player2 == "Unknown":
                        player2 = competitors[1].get("team", {}).get("displayName", "Unknown")

                    # Determine status
                    status_data = competition.get("status", {}).get("type", {})
                    status_name = status_data.get("name", "").lower()
                    if status_name == "final":
                        status = "finished"
                    elif status_name in ("in_progress", "halftime"):
                        status = "live"
                    else:
                        status = "scheduled"

                    # Get tournament name
                    tournament = event.get("name", "Tennis")

                    # Use espn_id as sofascore_id for merge compatibility
                    match_data = {
                        "sofascore_id": int(event_id),  # Used as match_id by merger
                        "espn_id": event_id,
                        "player1": player1,
                        "player2": player2,
                        "tournament": tournament,
                        "kickoff": kickoff,
                        "status": status,
                        "sport": "tennis",
                        "player1_normalized": _normalize_team_name(player1),
                        "player2_normalized": _normalize_team_name(player2),
                    }

                    matches.append(match_data)

            except Exception as e:
                logger.error(f"ESPN Tennis error: {e}")
                continue

    logger.info(f"Fetched {len(matches)} total tennis matches from ESPN")
    return matches


async def fetch_all_matches(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch all matches (football + tennis) with fallback chain.

    Fallback order:
    1. SofaScore (best coverage, but may be blocked)
    2. TheSportsDB (free, covers Romanian leagues)
    3. ESPN (major leagues + tennis)

    Returns:
        Dictionary with 'football' and 'tennis' keys
    """
    global _last_source_used

    # Try SofaScore first
    football_matches: list[dict[str, Any]] = []
    tennis_matches: list[dict[str, Any]] = []

    # Fetch football with fallback
    logger.info("Attempting to fetch football matches from SofaScore...")
    try:
        football_matches = await fetch_football_matches(target_date, days_ahead)
        if football_matches:
            _last_source_used = "sofascore"
            logger.info(f"SofaScore: got {len(football_matches)} football matches")
    except Exception as e:
        logger.warning(f"SofaScore football failed: {e}")

    # If SofaScore returned nothing, try fallbacks (combine for better coverage)
    if not football_matches:
        logger.info("SofaScore returned no football matches, trying fallback sources...")
        _last_source_used = "fallback"

        # Try TheSportsDB for broader league coverage (including Romanian)
        try:
            thesportsdb_matches = await _fetch_football_thesportsdb(target_date, days_ahead)
            if thesportsdb_matches:
                logger.info(f"TheSportsDB: got {len(thesportsdb_matches)} football matches")
                football_matches.extend(thesportsdb_matches)
        except Exception as e:
            logger.warning(f"TheSportsDB football failed: {e}")

        # Also try ESPN for major leagues (better data quality)
        try:
            espn_matches = await _fetch_football_espn(target_date, days_ahead)
            if espn_matches:
                logger.info(f"ESPN: got {len(espn_matches)} football matches")
                # Deduplicate by team names (ESPN might overlap with TheSportsDB)
                existing_keys = {
                    (m["home_team_normalized"], m["away_team_normalized"]) for m in football_matches
                }
                for match in espn_matches:
                    key = (match["home_team_normalized"], match["away_team_normalized"])
                    if key not in existing_keys:
                        football_matches.append(match)
                        existing_keys.add(key)
        except Exception as e:
            logger.warning(f"ESPN football failed: {e}")

    # Fetch tennis with fallback
    logger.info("Attempting to fetch tennis matches from SofaScore...")
    try:
        tennis_matches = await fetch_tennis_matches(target_date, days_ahead)
        if tennis_matches:
            logger.info(f"SofaScore: got {len(tennis_matches)} tennis matches")
    except Exception as e:
        logger.warning(f"SofaScore tennis failed: {e}")

    # If SofaScore returned nothing for tennis, try ESPN
    if not tennis_matches:
        logger.info("SofaScore returned no tennis matches, trying ESPN...")
        try:
            tennis_matches = await _fetch_tennis_espn(target_date, days_ahead)
            if tennis_matches:
                logger.info(f"ESPN: got {len(tennis_matches)} tennis matches")
        except Exception as e:
            logger.warning(f"ESPN tennis failed: {e}")

    if not football_matches and not tennis_matches:
        logger.error("All data sources failed to return matches!")

    return {
        "football": football_matches,
        "tennis": tennis_matches,
    }
