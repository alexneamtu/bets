"""
Odds scraper adapter using Playwright approach from OddsHarvester
Falls back to mock data when scraping fails
"""
import logging
from typing import List
from datetime import datetime, timedelta
import random

from app.models.match import Match, Odds

logger = logging.getLogger(__name__)

ROMANIAN_TEAMS = [
    "FCSB", "CFR Cluj", "Universitatea Craiova", "Rapid București",
    "Sepsi OSK", "Petrolul Ploiești", "Farul Constanța", "Dinamo București",
    "UTA Arad", "FC Botoșani", "Oțelul Galați", "FC Hermannstadt"
]

async def scrape_superbet_odds() -> List[Match]:
    """
    Scrape odds from Superbet.ro using Playwright

    TODO: Implement actual scraping using Playwright
    Pattern from OddsHarvester:
    1. Launch browser with anti-detection
    2. Navigate to https://www.superbet.ro/pariuri-sportive/fotbal/
    3. Wait for match rows to load
    4. Extract match data: teams, odds (1, X, 2), kickoff time
    5. Close browser

    Returns:
        List of Match objects with odds
    """
    logger.warning("Playwright scraper not yet implemented, using mock data")
    raise NotImplementedError("Scraping not yet implemented")

def generate_mock_matches(count: int = 8) -> List[Match]:
    """
    Generate realistic mock match data for testing

    Args:
        count: Number of matches to generate

    Returns:
        List of Match objects with realistic odds
    """
    matches = []
    used_teams = set()

    for i in range(count):
        available_teams = [t for t in ROMANIAN_TEAMS if t not in used_teams]
        if len(available_teams) < 2:
            used_teams.clear()
            available_teams = ROMANIAN_TEAMS.copy()

        home_team = random.choice(available_teams)
        available_teams.remove(home_team)
        away_team = random.choice(available_teams)

        used_teams.add(home_team)
        used_teams.add(away_team)

        home_strength = random.uniform(0.3, 0.7)

        if home_strength > 0.55:
            home_odds = round(random.uniform(1.50, 2.20), 2)
            away_odds = round(random.uniform(2.80, 5.00), 2)
        elif home_strength < 0.45:
            home_odds = round(random.uniform(2.80, 5.00), 2)
            away_odds = round(random.uniform(1.50, 2.20), 2)
        else:
            home_odds = round(random.uniform(2.20, 2.80), 2)
            away_odds = round(random.uniform(2.20, 2.80), 2)

        draw_odds = round(random.uniform(3.00, 3.80), 2)

        kickoff = datetime.now() + timedelta(days=random.randint(0, 7), hours=random.randint(0, 23))

        match = Match(
            id=i + 1,
            home_team=home_team,
            away_team=away_team,
            odds=Odds(**{"1": home_odds, "X": draw_odds, "2": away_odds}),
            kickoff=kickoff.isoformat() + "Z",
            league="Liga 1"
        )
        matches.append(match)

    logger.info(f"Generated {len(matches)} mock matches")
    return matches

async def get_matches() -> List[Match]:
    """
    Get matches with odds - attempts scraping, falls back to mock data

    Returns:
        List of Match objects
    """
    try:
        return await scrape_superbet_odds()
    except (NotImplementedError, Exception) as e:
        logger.info(f"Scraping failed or not implemented ({e}), using mock data")
        return generate_mock_matches(count=8)
