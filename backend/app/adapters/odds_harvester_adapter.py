"""
Odds scraper adapter using Playwright approach from OddsHarvester
Falls back to mock data when scraping fails
"""

import asyncio
import logging
import random
from datetime import datetime, timedelta
from typing import List, Set

from cachetools import TTLCache

from app.config import settings
from app.models.match import Match, Odds

logger = logging.getLogger(__name__)

# Cache matches for 5 minutes (300 seconds)
_match_cache: TTLCache[str, List[Match]] = TTLCache(maxsize=1, ttl=300)
_cache_lock = asyncio.Lock()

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


async def scrape_superbet_odds() -> List[Match]:
    """
    Scrape odds from Superbet.ro using Playwright
    """
    if settings.use_mock_data:
        logger.warning("Configured to use mock data, skipping scrape")
        raise NotImplementedError("Scraping skipped by config")

    logger.warning("Playwright scraper not yet implemented, using mock data")
    raise NotImplementedError("Scraping not yet implemented")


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
        kickoff = datetime.now() + timedelta(days=days_offset, hours=hours_offset)

        match = Match(
            id=i + 1,
            home_team=home_team,
            away_team=away_team,
            odds=Odds(**{"1": home_odds, "X": draw_odds, "2": away_odds}),
            kickoff=kickoff.isoformat() + "Z",
            league="Liga 1",
        )
        matches.append(match)

    logger.info(f"Generated {len(matches)} mock matches")
    return matches


async def get_matches() -> List[Match]:
    """
    Get matches with odds - attempts scraping, falls back to mock data
    Cached to avoid frequent regeneration/scraping
    """
    async with _cache_lock:
        if "matches" in _match_cache:
            logger.info("Returning cached matches")
            # The cache doesn't know the type, so we cast/assume it's correct
            return _match_cache["matches"]

        try:
            matches = await scrape_superbet_odds()
        except (NotImplementedError, Exception) as e:
            logger.info(f"Scraping failed or not implemented ({e}), using mock data")
            matches = generate_mock_matches(count=settings.mock_match_count)

        _match_cache["matches"] = matches
        logger.info(f"Cached {len(matches)} matches")
        return matches


def clear_match_cache() -> None:
    """Clear the match cache (useful for testing)."""
    _match_cache.clear()
