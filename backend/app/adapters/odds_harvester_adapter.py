"""
Odds scraper adapter using database cache.
Falls back to mock data when database is empty.
"""

import asyncio
import logging
import random
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, List, Optional, Set

from app.config import settings
from app.db.session import get_session
from app.models.match import Match, Odds
from app.repositories.match_cache_repository import MatchCacheRepository

if TYPE_CHECKING:
    from app.services.scraping_service import ScrapingService

logger = logging.getLogger(__name__)

# Global service instance (lazily initialized)
_scraping_service: Optional["ScrapingService"] = None
_service_lock = asyncio.Lock()

ROMANIAN_TEAMS = [
    "FCSB",
    "CFR Cluj",
    "Universitatea Craiova",
    "Rapid București",
    "Sepsi OSK",
    "Petrolul Ploiești",
    "Farul Constanța",
    "Dinamo București",
    "UTA Arad",
    "FC Botoșani",
    "Oțelul Galați",
    "FC Hermannstadt",
]


async def _get_scraping_service() -> Optional["ScrapingService"]:
    """Get or create ScrapingService instance"""
    global _scraping_service
    async with _service_lock:
        if _scraping_service is None:
            logger.debug("ScrapingService not configured - use set_scraping_service()")
            return None
        return _scraping_service


def set_scraping_service(service: "ScrapingService") -> None:
    """Set the scraping service instance (for dependency injection)"""
    global _scraping_service
    _scraping_service = service
    logger.info("ScrapingService configured for odds_harvester_adapter")


def clear_scraping_service() -> None:
    """Clear the scraping service instance (useful for testing)"""
    global _scraping_service
    _scraping_service = None
    logger.debug("ScrapingService cleared")


def _normalize_status(status: str) -> str:
    """Normalize SofaScore status to frontend-expected values."""
    status_map = {
        "scheduled": "upcoming",
        "notstarted": "upcoming",
        "finished": "completed",
        "live": "live",
        "canceled": "canceled",
        "cancelled": "canceled",
        "postponed": "postponed",
    }
    return status_map.get(status.lower(), "upcoming")


# Estimated maximum match duration by sport (in hours)
MATCH_DURATION_HOURS = {
    "football": 3,  # ~2 hours + buffer
    "tennis": 5,  # Grand Slam matches can go 5+ hours
}


def _normalize_kickoff_to_utc(kickoff_str: str | None) -> str:
    """
    Normalize kickoff time to UTC ISO format with Z suffix.

    This ensures the frontend parses the time as UTC, not local time.
    Input formats handled:
    - ISO with Z suffix: "2026-01-22T12:56:00Z"
    - ISO with offset: "2026-01-22T12:56:00+00:00"
    - Naive ISO (assumed UTC): "2026-01-22T12:56:00"
    """
    if not kickoff_str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        # Already has Z suffix
        if kickoff_str.endswith("Z"):
            return kickoff_str

        # Parse and convert to UTC
        if "+" in kickoff_str or kickoff_str.count("-") > 2:
            # Has timezone offset
            dt = datetime.fromisoformat(kickoff_str.replace("Z", "+00:00"))
        else:
            # Naive datetime - assume UTC
            dt = datetime.fromisoformat(kickoff_str).replace(tzinfo=timezone.utc)

        # Return as UTC with Z suffix
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_status_from_kickoff(
    kickoff_str: str | None,
    explicit_status: str | None,
    sport: str = "football",
) -> str:
    """
    Compute match status from kickoff time, respecting explicit statuses.

    Explicit statuses like 'canceled', 'postponed', 'live' take precedence.
    Otherwise, status is computed from kickoff time:
    - Future kickoff -> 'upcoming'
    - Within match duration -> 'live'
    - Past match duration -> 'completed'
    """
    # Explicit statuses that can't be computed from time
    if explicit_status:
        normalized = _normalize_status(explicit_status)
        if normalized in ("canceled", "postponed", "live", "completed"):
            return normalized

    # Compute from kickoff time
    if not kickoff_str:
        return "upcoming"

    try:
        # Parse kickoff time
        if kickoff_str.endswith("Z"):
            kickoff_str = kickoff_str.replace("Z", "+00:00")
        kickoff = datetime.fromisoformat(kickoff_str)

        # Make timezone-aware if naive
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        time_diff = now - kickoff
        hours_since_kickoff = time_diff.total_seconds() / 3600

        if hours_since_kickoff < 0:
            return "upcoming"

        max_duration = MATCH_DURATION_HOURS.get(sport, 3)
        if hours_since_kickoff < max_duration:
            return "live"

        return "completed"
    except (ValueError, TypeError):
        return "upcoming"


def _convert_scraping_response_to_matches(
    matches_data: List[dict[str, Any]], sport: str = "football"
) -> List[Match]:
    """
    Convert ScrapingService response matches (dicts) to Match Pydantic models.

    The ScrapingService returns matches as dictionaries with fields like:
    - home_team, away_team (football) or player1, player2 (tennis)
    - home_win_odds, draw_odds, away_win_odds (football)
    - player1_odds, player2_odds (tennis)
    - kickoff, match_id

    This converts them to the Match model expected by the API.
    """
    result: List[Match] = []
    for idx, match_dict in enumerate(matches_data):
        try:
            # Normalize kickoff to UTC with Z suffix for consistent frontend parsing
            raw_kickoff = match_dict.get("kickoff")
            kickoff_str = _normalize_kickoff_to_utc(raw_kickoff)
            explicit_status = match_dict.get("status")

            if sport == "tennis":
                # Tennis matches have player1/player2 and no draw
                match = Match(
                    id=match_dict.get("match_id", idx + 1000),  # Offset tennis IDs
                    home_team=match_dict["player1"],
                    away_team=match_dict["player2"],
                    odds=Odds(
                        **{
                            "1": match_dict["player1_odds"],
                            "X": 50.0,  # No draw in tennis, use high odds
                            "2": match_dict["player2_odds"],
                        }
                    ),
                    kickoff=kickoff_str,
                    league=match_dict.get("tournament", "Tennis"),
                    sport="tennis",
                    status=_compute_status_from_kickoff(kickoff_str, explicit_status, "tennis"),
                )
            else:
                # Football matches
                match = Match(
                    id=match_dict.get("match_id", idx + 1),
                    home_team=match_dict["home_team"],
                    away_team=match_dict["away_team"],
                    odds=Odds(
                        **{
                            "1": match_dict["home_win_odds"],
                            "X": match_dict["draw_odds"],
                            "2": match_dict["away_win_odds"],
                        }
                    ),
                    kickoff=kickoff_str,
                    league=match_dict.get("league", "Unknown"),
                    sport="football",
                    status=_compute_status_from_kickoff(kickoff_str, explicit_status, "football"),
                )
            result.append(match)
        except (KeyError, ValueError) as e:
            logger.warning(f"Failed to convert match data: {e}, skipping match")
            continue
    return result


def generate_mock_matches(count: int = 0) -> List[Match]:
    """
    Generate realistic mock match data for testing
    """
    if count == 0:
        count = settings.mock_match_count

    matches: List[Match] = []
    used_teams: Set[str] = set()

    for i in range(count):
        available_teams = [t for t in ROMANIAN_TEAMS if t not in used_teams]
        if len(available_teams) < 2:
            used_teams.clear()
            available_teams = ROMANIAN_TEAMS.copy()

        home_team = random.choice(available_teams)  # nosec B311
        available_teams.remove(home_team)
        away_team = random.choice(available_teams)  # nosec B311

        used_teams.add(home_team)
        used_teams.add(away_team)

        home_strength = random.uniform(0.3, 0.7)  # nosec B311

        if home_strength > 0.55:
            home_odds = round(random.uniform(1.50, 2.20), 2)  # nosec B311
            away_odds = round(random.uniform(2.80, 5.00), 2)  # nosec B311
        elif home_strength < 0.45:
            home_odds = round(random.uniform(2.80, 5.00), 2)  # nosec B311
            away_odds = round(random.uniform(1.50, 2.20), 2)  # nosec B311
        else:
            home_odds = round(random.uniform(2.20, 2.80), 2)  # nosec B311
            away_odds = round(random.uniform(2.20, 2.80), 2)  # nosec B311

        draw_odds = round(random.uniform(3.00, 3.80), 2)  # nosec B311

        days_offset = random.randint(0, 7)  # nosec B311
        hours_offset = random.randint(0, 23)  # nosec B311
        kickoff = datetime.now(timezone.utc) + timedelta(days=days_offset, hours=hours_offset)

        match = Match(
            id=i + 1,
            home_team=home_team,
            away_team=away_team,
            odds=Odds(**{"1": home_odds, "X": draw_odds, "2": away_odds}),
            kickoff=kickoff.isoformat(),
            league="Liga 1",
        )
        matches.append(match)

    logger.info(f"Generated {len(matches)} mock matches")
    return matches


async def get_matches() -> List[Match]:
    """
    Get matches with odds from database cache.

    Returns:
        List of Match objects with odds data
    """
    all_matches: List[Match] = []

    try:
        async with get_session() as session:
            repo = MatchCacheRepository(session)

            # Load football matches from database
            football_data, football_meta = await repo.load_matches("football")
            if football_data:
                football_matches = _convert_scraping_response_to_matches(
                    football_data, sport="football"
                )
                if football_matches:
                    logger.info(
                        f"Got {len(football_matches)} football matches from database "
                        f"(freshness={football_meta.get('freshness', 'unknown') if football_meta else 'unknown'}, "
                        f"age={football_meta.get('minutes_old', '?') if football_meta else '?'} min)"
                    )
                    all_matches.extend(football_matches)

            # Load tennis matches from database
            tennis_data, tennis_meta = await repo.load_matches("tennis")
            if tennis_data:
                tennis_matches = _convert_scraping_response_to_matches(tennis_data, sport="tennis")
                if tennis_matches:
                    logger.info(
                        f"Got {len(tennis_matches)} tennis matches from database "
                        f"(freshness={tennis_meta.get('freshness', 'unknown') if tennis_meta else 'unknown'}, "
                        f"age={tennis_meta.get('minutes_old', '?') if tennis_meta else '?'} min)"
                    )
                    all_matches.extend(tennis_matches)

    except Exception as e:
        logger.error(f"Failed to load matches from database: {e}")

    if all_matches:
        return all_matches

    # No cached data available - return empty list
    logger.warning("No cached data available. Run the daily job to scrape matches.")
    return []
