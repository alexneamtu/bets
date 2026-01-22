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
                    kickoff=match_dict.get("kickoff") or datetime.now(timezone.utc).isoformat(),
                    league=match_dict.get("tournament", "Tennis"),
                    sport="tennis",
                    status=_normalize_status(match_dict.get("status", "scheduled")),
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
                    kickoff=match_dict.get("kickoff") or datetime.now(timezone.utc).isoformat(),
                    league=match_dict.get("league", "Unknown"),
                    sport="football",
                    status=_normalize_status(match_dict.get("status", "scheduled")),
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
