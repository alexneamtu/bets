"""
SofaScore adapter for fetching match data with correct leagues.

SofaScore provides accurate match metadata (teams, leagues, kickoff times)
but does NOT provide odds. Odds must come from a separate source (Superbet).
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

# SofaScore API endpoints
SOFASCORE_BASE_URL = "https://api.sofascore.com/api/v1"
SOFASCORE_FOOTBALL_EVENTS = f"{SOFASCORE_BASE_URL}/sport/football/scheduled-events"
SOFASCORE_TENNIS_EVENTS = f"{SOFASCORE_BASE_URL}/sport/tennis/scheduled-events"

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
    """Make a rate-limited request to SofaScore API."""
    global _last_request_time

    async with _request_lock:
        # Enforce rate limiting
        if _last_request_time:
            elapsed = (datetime.now(timezone.utc) - _last_request_time).total_seconds()
            if elapsed < MIN_REQUEST_INTERVAL:
                await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)

        try:
            response = await client.get(url, params=params)
            _last_request_time = datetime.now(timezone.utc)

            if response.status_code == 200:
                data: dict[str, Any] = response.json()
                return data
            elif response.status_code == 429:
                logger.warning("SofaScore rate limit hit, waiting 5 seconds")
                await asyncio.sleep(5)
                return None
            else:
                logger.debug(f"SofaScore returned {response.status_code} for {url}")
                return None
        except Exception as e:
            logger.error(f"SofaScore request failed: {e}")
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


async def fetch_all_matches(
    target_date: Optional[date] = None,
    days_ahead: int = 3,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch all matches (football + tennis) from SofaScore.

    Returns:
        Dictionary with 'football' and 'tennis' keys
    """
    football_task = fetch_football_matches(target_date, days_ahead)
    tennis_task = fetch_tennis_matches(target_date, days_ahead)

    results = await asyncio.gather(
        football_task,
        tennis_task,
        return_exceptions=True,
    )

    # Handle exceptions with explicit type annotations
    football_matches: list[dict[str, Any]] = (
        [] if isinstance(results[0], BaseException) else results[0]
    )
    tennis_matches: list[dict[str, Any]] = (
        [] if isinstance(results[1], BaseException) else results[1]
    )

    if isinstance(results[0], BaseException):
        logger.error(f"Failed to fetch football matches: {results[0]}")
    if isinstance(results[1], BaseException):
        logger.error(f"Failed to fetch tennis matches: {results[1]}")

    return {
        "football": football_matches,
        "tennis": tennis_matches,
    }
