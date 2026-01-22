#!/usr/bin/env python3
"""
Script to update the 2026-01-21 daily pick results.

Match results (home bet "1" for all):
- Betim vs URT MG: 0-2 → LOST
- Watford vs Portsmouth: 1-1 → LOST (draw)
- Juventus vs Benfica: 2-0 → WON
- Atalanta vs Athletic Bilbao: 2-3 → LOST
- Operario PR vs Cascavel: 2-1 → WON

Best Bet (3-match accumulator): LOST (needs all to win)
Alternative (2/5 system): 2 wins → WON

Usage:
    python scripts/update_2026_01_21_results.py
"""

import asyncio
import json
import os
import sys
from datetime import date
from math import comb

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.models import DailyPick

# Production database URL (from Coolify)
# Override with environment variables if needed
DB_USER = os.getenv("DB_USER", "bets_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "bets_pass")  # Local dev default
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "bets_db")

DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Match results for 2026-01-21
# These are for the LOCAL database matches (different from production)
MATCH_RESULTS = {
    # Local database matches
    ("Betim", "URT MG"): {"home_score": 0, "away_score": 2},  # Home LOST
    ("Arsenal (F)", "Manchester United (F)"): {"home_score": 0, "away_score": 1},  # Home LOST
    ("TS Galaxy", "Marumo Gallants"): {"home_score": 2, "away_score": 0},  # Home WON
    # Al Zulfi vs Al Jandal - result not found online (Saudi Division 1)
    # Botev Plovdiv vs Partizan - result not found (friendly in Turkey)

    # Production database matches (for reference - different picks)
    ("Watford", "Portsmouth"): {"home_score": 1, "away_score": 1},  # Home LOST (draw)
    ("Juventus", "Benfica"): {"home_score": 2, "away_score": 0},  # Home WON
    ("Atalanta", "Athletic Bilbao"): {"home_score": 2, "away_score": 3},  # Home LOST
    ("Operario PR", "Cascavel"): {"home_score": 2, "away_score": 1},  # Home WON
    ("Operário-PR", "Cascavel"): {"home_score": 2, "away_score": 1},
    ("Operário PR", "Cascavel"): {"home_score": 2, "away_score": 1},
}


def normalize_team_name(name: str) -> str:
    """Normalize team name for matching."""
    import unicodedata

    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return normalized.lower().strip()


def get_match_result(home: str, away: str) -> dict | None:
    """Find match result by team names (fuzzy matching)."""
    home_norm = normalize_team_name(home)
    away_norm = normalize_team_name(away)

    for (h, a), result in MATCH_RESULTS.items():
        h_norm = normalize_team_name(h)
        a_norm = normalize_team_name(a)

        # Check if normalized names contain each other
        home_match = home_norm in h_norm or h_norm in home_norm
        away_match = away_norm in a_norm or a_norm in away_norm

        if home_match and away_match:
            return result

    return None


def evaluate_bet(bet_code: str, home_score: int, away_score: int) -> bool:
    """Check if a bet won."""
    if bet_code == "1":
        return home_score > away_score
    elif bet_code == "X":
        return home_score == away_score
    elif bet_code == "2":
        return away_score > home_score
    return False


def calculate_accumulator_result(selections: list[dict]) -> tuple[str, int, list[bool]]:
    """Calculate accumulator result.

    Returns: (result, legs_won, leg_outcomes)
    """
    leg_outcomes = []
    legs_won = 0

    for sel in selections:
        home = sel.get("home_team", "")
        away = sel.get("away_team", "")
        bet_code = sel.get("bet_code", "1")

        result = get_match_result(home, away)
        if not result:
            print(f"  WARNING: No result found for {home} vs {away}")
            leg_outcomes.append(False)
            continue

        won = evaluate_bet(bet_code, result["home_score"], result["away_score"])
        leg_outcomes.append(won)
        if won:
            legs_won += 1

        print(f"  {home} vs {away}: {result['home_score']}-{result['away_score']} "
              f"(bet={bet_code}) -> {'WON' if won else 'LOST'}")

    # Accumulator: all must win
    if legs_won == len(selections):
        return "won", legs_won, leg_outcomes
    else:
        return "lost", legs_won, leg_outcomes


def calculate_system_result(selections: list[dict]) -> tuple[str, int, list[bool]]:
    """Calculate 2/5 system result.

    Returns: (result, legs_won, leg_outcomes)
    """
    leg_outcomes = []
    legs_won = 0

    for sel in selections:
        home = sel.get("home_team", "")
        away = sel.get("away_team", "")
        bet_code = sel.get("bet_code", "1")

        result = get_match_result(home, away)
        if not result:
            print(f"  WARNING: No result found for {home} vs {away}")
            leg_outcomes.append(False)
            continue

        won = evaluate_bet(bet_code, result["home_score"], result["away_score"])
        leg_outcomes.append(won)
        if won:
            legs_won += 1

        print(f"  {home} vs {away}: {result['home_score']}-{result['away_score']} "
              f"(bet={bet_code}) -> {'WON' if won else 'LOST'}")

    # 2/5 system: at least 2 must win
    if legs_won >= 2:
        return "won", legs_won, leg_outcomes
    else:
        return "lost", legs_won, leg_outcomes


def calculate_system_pnl(
    selections: list[dict],
    leg_outcomes: list[bool],
    stake: float,
    legs_won: int,
) -> float:
    """Calculate PNL for 2/5 system bet."""
    if legs_won < 2:
        return -stake

    # 2/5 system has C(5,2) = 10 combinations
    stake_per_combo = stake / 10

    # Find winning combinations
    winning_combos = 0
    total_payout = 0.0

    # Get odds for selections that won
    for i in range(len(selections)):
        for j in range(i + 1, len(selections)):
            if leg_outcomes[i] and leg_outcomes[j]:
                # This 2-combo won
                combo_odds = selections[i].get("odds", 1.0) * selections[j].get("odds", 1.0)
                total_payout += stake_per_combo * combo_odds
                winning_combos += 1

    print(f"  System: {winning_combos} winning combinations, total payout: {total_payout:.2f}")
    return round(total_payout - stake, 2)


async def update_results():
    """Update the 2026-01-21 daily pick results."""
    print(f"Connecting to database: {DB_HOST}:{DB_PORT}/{DB_NAME}")
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    target_date = date(2026, 1, 21)

    async with async_session() as session:
        # Get the pick for 2026-01-21
        stmt = select(DailyPick).where(DailyPick.date == target_date)
        result = await session.execute(stmt)
        pick = result.scalar_one_or_none()

        if not pick:
            print(f"No daily pick found for {target_date}")
            return

        print(f"\nFound daily pick for {target_date}")
        print(f"Current status: best_bet={pick.best_bet_result}, alt={pick.alt_result}")

        # Parse selections
        best_bet_selections = json.loads(pick.best_bet_selections)
        alt_selections = json.loads(pick.alt_selections)

        print(f"\n--- Best Bet ({len(best_bet_selections)}-match accumulator) ---")
        print(f"Combined odds: {pick.best_bet_odds}, Stake: {pick.best_bet_stake}")
        best_bet_result, best_bet_won, _ = calculate_accumulator_result(best_bet_selections)

        if best_bet_result == "won":
            best_bet_pnl = round(pick.best_bet_stake * (pick.best_bet_odds - 1), 2)
        else:
            best_bet_pnl = -pick.best_bet_stake

        print(f"Result: {best_bet_result.upper()} ({best_bet_won}/{len(best_bet_selections)} won)")
        print(f"PNL: {best_bet_pnl:.2f} RON")

        print(f"\n--- Alternative (2/5 System) ---")
        print(f"Stake: {pick.alt_stake}")
        alt_result, alt_won, alt_outcomes = calculate_system_result(alt_selections)

        if alt_result == "won":
            alt_pnl = calculate_system_pnl(alt_selections, alt_outcomes, pick.alt_stake, alt_won)
        else:
            alt_pnl = -pick.alt_stake

        print(f"Result: {alt_result.upper()} ({alt_won}/5 won)")
        print(f"PNL: {alt_pnl:.2f} RON")

        # Update the database
        print("\n--- Updating database ---")
        stmt = (
            update(DailyPick)
            .where(DailyPick.date == target_date)
            .values(
                best_bet_result=best_bet_result,
                best_bet_pnl=best_bet_pnl,
                alt_result=alt_result,
                alt_pnl=alt_pnl,
            )
        )
        await session.execute(stmt)
        await session.commit()
        print(f"Updated {target_date} daily pick successfully!")

        print(f"\n--- Summary ---")
        print(f"Best Bet: {best_bet_result.upper()} (PNL: {best_bet_pnl:+.2f} RON)")
        print(f"Alternative: {alt_result.upper()} (PNL: {alt_pnl:+.2f} RON)")
        print(f"Total PNL: {best_bet_pnl + alt_pnl:+.2f} RON")

    await engine.dispose()


def main():
    asyncio.run(update_results())


if __name__ == "__main__":
    main()
