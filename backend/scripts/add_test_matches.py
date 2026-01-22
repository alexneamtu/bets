#!/usr/bin/env python3
"""
Script to add test matches with different statuses for UI testing.
All test matches are tagged with [TEST] prefix for easy identification and cleanup.

Usage:
    python scripts/add_test_matches.py add      # Add test matches
    python scripts/add_test_matches.py remove   # Remove test matches
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.models import ScrapedMatchCache

# Build database URL from environment variables
DB_USER = os.getenv("DB_USER", "bets_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "bets_pass")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "bets_db")

DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

TEST_PREFIX = "[TEST]"


def get_test_matches() -> list[dict]:
    """Generate test matches with different statuses."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    return [
        # Football - Upcoming (2 hours from now)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} FC Barcelona",
            "away_team": f"{TEST_PREFIX} Real Madrid",
            "league": f"{TEST_PREFIX} La Liga",
            "kickoff": (now + timedelta(hours=2)).isoformat(),
            "home_win_odds": 2.10,
            "draw_odds": 3.40,
            "away_win_odds": 3.20,
        },
        # Football - Live (started 1 hour ago)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Manchester United",
            "away_team": f"{TEST_PREFIX} Liverpool",
            "league": f"{TEST_PREFIX} Premier League",
            "kickoff": (now - timedelta(hours=1)).isoformat(),
            "home_win_odds": 2.50,
            "draw_odds": 3.30,
            "away_win_odds": 2.80,
            "status": "live",
        },
        # Football - Completed (finished 5 hours ago)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Bayern Munich",
            "away_team": f"{TEST_PREFIX} Borussia Dortmund",
            "league": f"{TEST_PREFIX} Bundesliga",
            "kickoff": (now - timedelta(hours=5)).isoformat(),
            "home_win_odds": 1.85,
            "draw_odds": 3.60,
            "away_win_odds": 4.00,
            "status": "completed",
        },
        # Football - Canceled
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Juventus",
            "away_team": f"{TEST_PREFIX} AC Milan",
            "league": f"{TEST_PREFIX} Serie A",
            "kickoff": (now - timedelta(hours=2)).isoformat(),
            "home_win_odds": 2.20,
            "draw_odds": 3.25,
            "away_win_odds": 3.40,
            "status": "canceled",
        },
        # Football - Postponed
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} PSG",
            "away_team": f"{TEST_PREFIX} Marseille",
            "league": f"{TEST_PREFIX} Ligue 1",
            "kickoff": (now + timedelta(hours=1)).isoformat(),
            "home_win_odds": 1.70,
            "draw_odds": 3.80,
            "away_win_odds": 5.00,
            "status": "postponed",
        },
        # Tennis - Upcoming
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Novak Djokovic",
            "player2": f"{TEST_PREFIX} Rafael Nadal",
            "tournament": f"{TEST_PREFIX} Australian Open",
            "kickoff": (now + timedelta(hours=3)).isoformat(),
            "odds1": 1.65,
            "odds2": 2.25,
        },
        # Tennis - Live
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Carlos Alcaraz",
            "player2": f"{TEST_PREFIX} Jannik Sinner",
            "tournament": f"{TEST_PREFIX} Wimbledon",
            "kickoff": (now - timedelta(hours=2)).isoformat(),
            "odds1": 1.90,
            "odds2": 1.95,
            "status": "live",
        },
        # Tennis - Completed
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Roger Federer",
            "player2": f"{TEST_PREFIX} Andy Murray",
            "tournament": f"{TEST_PREFIX} US Open",
            "kickoff": (now - timedelta(hours=6)).isoformat(),
            "odds1": 1.50,
            "odds2": 2.60,
            "status": "completed",
        },
    ]


async def add_test_matches():
    """Add test matches to the database."""
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    test_matches = get_test_matches()

    async with async_session() as session:
        count = 0
        for match in test_matches:
            sport = match.get("sport", "football")

            if sport == "tennis":
                home_team = match.get("player1", "")
                away_team = match.get("player2", "")
                home_odds = match.get("odds1", 0)
                away_odds = match.get("odds2", 0)
                draw_odds = None
                league = match.get("tournament", "Unknown")
            else:
                home_team = match.get("home_team", "")
                away_team = match.get("away_team", "")
                home_odds = match.get("home_win_odds", 0)
                away_odds = match.get("away_win_odds", 0)
                draw_odds = match.get("draw_odds")
                league = match.get("league", "Unknown")

            kickoff_str = match.get("kickoff")
            kickoff = datetime.fromisoformat(kickoff_str) if kickoff_str else now

            stmt = insert(ScrapedMatchCache).values(
                sport=sport,
                home_team=home_team,
                away_team=away_team,
                league=league,
                kickoff=kickoff,
                home_odds=home_odds,
                draw_odds=draw_odds,
                away_odds=away_odds,
                scraped_at=now,
                match_data=json.dumps(match, default=str),
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_match_cache",
                set_={
                    "home_odds": stmt.excluded.home_odds,
                    "draw_odds": stmt.excluded.draw_odds,
                    "away_odds": stmt.excluded.away_odds,
                    "scraped_at": stmt.excluded.scraped_at,
                    "match_data": stmt.excluded.match_data,
                },
            )
            await session.execute(stmt)
            count += 1
            print(f"  Added: {home_team} vs {away_team} ({sport})")

        await session.commit()
        print(f"\nAdded {count} test matches to database")

    await engine.dispose()


async def remove_test_matches():
    """Remove all test matches from the database."""
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Delete matches where home_team or away_team starts with TEST_PREFIX
        stmt = delete(ScrapedMatchCache).where(
            ScrapedMatchCache.home_team.startswith(TEST_PREFIX)
        )
        result = await session.execute(stmt)
        deleted = result.rowcount or 0
        await session.commit()
        print(f"Removed {deleted} test matches from database")

    await engine.dispose()


async def list_test_matches():
    """List all test matches in the database."""
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        stmt = select(ScrapedMatchCache).where(
            ScrapedMatchCache.home_team.startswith(TEST_PREFIX)
        )
        result = await session.execute(stmt)
        matches = result.scalars().all()

        if not matches:
            print("No test matches found")
            return

        print(f"Found {len(matches)} test matches:\n")
        for m in matches:
            match_data = json.loads(m.match_data) if m.match_data else {}
            status = match_data.get("status", "computed from kickoff")
            print(f"  [{m.sport}] {m.home_team} vs {m.away_team}")
            print(f"    League: {m.league}")
            print(f"    Kickoff: {m.kickoff}")
            print(f"    Status: {status}")
            print()

    await engine.dispose()


def main():
    if len(sys.argv) < 2:
        print("Usage: python add_test_matches.py [add|remove|list]")
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == "add":
        print("Adding test matches...")
        asyncio.run(add_test_matches())
    elif command == "remove":
        print("Removing test matches...")
        asyncio.run(remove_test_matches())
    elif command == "list":
        print("Listing test matches...")
        asyncio.run(list_test_matches())
    else:
        print(f"Unknown command: {command}")
        print("Usage: python add_test_matches.py [add|remove|list]")
        sys.exit(1)


if __name__ == "__main__":
    main()
