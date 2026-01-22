#!/usr/bin/env python3
"""
Backtest script to evaluate pick accuracy over the last 7 days.

Uses the actual production code to:
1. Generate picks for historical matches
2. Fetch actual results
3. Calculate accuracy metrics

Usage:
    python scripts/backtest_picks.py [--days 7] [--stake 10]
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.jobs.results_checker_job import determine_outcome
from app.services.value_filter_service import find_value_bets

# API sources for historical match data
# Football-Data.org - Free tier with major European leagues (needs API key)
# Get free key at: https://www.football-data.org/client/register
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/matches"
FOOTBALL_DATA_API_KEY = os.getenv("FOOTBALL_DATA_API_KEY", "")
# TheSportsDB as fallback
THESPORTSDB_URL = "https://www.thesportsdb.com/api/v1/json/3/eventsday.php"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# Cache for competition matches to avoid repeated API calls
_fd_cache: dict[str, list[dict[str, Any]]] = {}
_fd_cache_lock = asyncio.Lock()


async def fetch_from_football_data(
    client: httpx.AsyncClient, target_date: date
) -> list[dict[str, Any]]:
    """Fetch matches from football-data.org (free tier, major European leagues).

    Get a free API key at: https://www.football-data.org/client/register
    Set FOOTBALL_DATA_API_KEY in your environment.
    """
    matches = []

    if not FOOTBALL_DATA_API_KEY:
        logger.debug("Football-Data.org: No API key set (FOOTBALL_DATA_API_KEY)")
        return matches

    # Free tier competitions - prioritize top leagues
    competitions = ["PL", "BL1", "SA", "PD", "FL1"]
    target_str = target_date.isoformat()

    for comp in competitions:
        # Check cache first (thread-safe access)
        async with _fd_cache_lock:
            cached = _fd_cache.get(comp)

        if cached is not None:
            comp_matches = cached
        else:
            try:
                response = await client.get(
                    f"https://api.football-data.org/v4/competitions/{comp}/matches",
                    params={"status": "FINISHED"},
                    headers={"X-Auth-Token": FOOTBALL_DATA_API_KEY},
                )

                if response.status_code == 200:
                    data = response.json()
                    comp_matches = data.get("matches", [])
                    async with _fd_cache_lock:
                        _fd_cache[comp] = comp_matches
                    logger.debug(f"Cached {len(comp_matches)} matches from {comp}")
                elif response.status_code == 429:
                    logger.warning(f"Football-Data.org rate limit hit on {comp}")
                    await asyncio.sleep(60)  # Wait 1 minute on rate limit
                    continue
                else:
                    continue

                # Rate limit: 10 requests/minute on free tier
                await asyncio.sleep(6)  # 6 seconds between requests = 10/minute

            except httpx.RequestError as e:
                logger.debug(f"Football-Data.org request error ({comp}): {e}")
                continue

        # Filter cached matches by date
        for match in comp_matches:
            match_date = match.get("utcDate", "")[:10]
            if match_date != target_str:
                continue

            score = match.get("score", {}).get("fullTime", {})
            home_score = score.get("home")
            away_score = score.get("away")

            if home_score is None or away_score is None:
                continue

            matches.append(
                {
                    "match_id": match.get("id", 0),
                    "home_team": match.get("homeTeam", {}).get("name", "Unknown"),
                    "away_team": match.get("awayTeam", {}).get("name", "Unknown"),
                    "league": match.get("competition", {}).get("name", "Unknown"),
                    "kickoff": match.get("utcDate", ""),
                    "status": "finished",
                    "home_score": int(home_score),
                    "away_score": int(away_score),
                }
            )

    if matches:
        logger.info(f"Football-Data.org: {len(matches)} matches")

    return matches


async def fetch_from_thesportsdb(
    client: httpx.AsyncClient, target_date: date
) -> list[dict[str, Any]]:
    """Fetch matches from TheSportsDB (free, global coverage)."""
    matches = []
    date_str = target_date.strftime("%Y-%m-%d")

    try:
        response = await client.get(
            THESPORTSDB_URL,
            params={"d": date_str, "s": "Soccer"},
        )

        if response.status_code == 200:
            data = response.json()
            events = data.get("events") or []

            for event in events:
                home_score = event.get("intHomeScore")
                away_score = event.get("intAwayScore")

                if home_score is None or away_score is None:
                    continue

                league_name = event.get("strLeague", "Unknown")
                country = event.get("strCountry", "")
                league = f"{country} - {league_name}" if country else league_name

                matches.append(
                    {
                        "match_id": int(event.get("idEvent", 0)),
                        "home_team": event.get("strHomeTeam", "Unknown"),
                        "away_team": event.get("strAwayTeam", "Unknown"),
                        "league": league,
                        "kickoff": f"{event.get('dateEvent', '')}T{event.get('strTime', '00:00:00')}Z",
                        "status": "finished",
                        "home_score": int(home_score),
                        "away_score": int(away_score),
                    }
                )

            logger.info(f"TheSportsDB: {len(matches)} matches")

    except Exception as e:
        logger.error(f"TheSportsDB error: {e}")

    return matches


async def fetch_matches_for_date(target_date: date) -> list[dict[str, Any]]:
    """Fetch matches that occurred on a specific date from multiple sources."""
    seen_matches: set[tuple[str, str]] = set()
    all_matches = []

    async with httpx.AsyncClient(timeout=15.0) as client:
        # Try Football-Data.org first (better quality for major leagues)
        fd_matches = await fetch_from_football_data(client, target_date)
        for match in fd_matches:
            match_key = (match["home_team"].lower(), match["away_team"].lower())
            if match_key not in seen_matches:
                seen_matches.add(match_key)
                all_matches.append(match)

        # Add TheSportsDB matches (broader coverage)
        await asyncio.sleep(0.5)  # Rate limiting
        tsdb_matches = await fetch_from_thesportsdb(client, target_date)
        for match in tsdb_matches:
            match_key = (match["home_team"].lower(), match["away_team"].lower())
            if match_key not in seen_matches:
                seen_matches.add(match_key)
                all_matches.append(match)

    logger.info(f"Total: {len(all_matches)} finished matches for {target_date}")
    return all_matches


def generate_mock_odds(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Generate approximate odds based on typical market distributions.

    For backtesting, we estimate what the pre-match odds might have been.
    This creates varied odds to test if the model can identify value.

    Note: In production, you'd want actual historical odds data.
    """
    import random

    matches_with_odds = []

    # Typical odds distributions for different scenarios
    odds_scenarios = [
        {"home_win_odds": 1.50, "draw_odds": 4.00, "away_win_odds": 6.00},  # Strong home favorite
        {"home_win_odds": 1.80, "draw_odds": 3.50, "away_win_odds": 4.50},  # Moderate home favorite
        {"home_win_odds": 2.10, "draw_odds": 3.30, "away_win_odds": 3.50},  # Slight home favorite
        {"home_win_odds": 2.50, "draw_odds": 3.20, "away_win_odds": 2.90},  # Even match
        {"home_win_odds": 3.00, "draw_odds": 3.30, "away_win_odds": 2.40},  # Slight away favorite
        {"home_win_odds": 4.00, "draw_odds": 3.50, "away_win_odds": 1.90},  # Moderate away favorite
        {"home_win_odds": 5.50, "draw_odds": 4.00, "away_win_odds": 1.60},  # Strong away favorite
    ]

    for match in matches:
        home_team = match.get("home_team", "")
        away_team = match.get("away_team", "")

        # Skip if no team names
        if not home_team or not away_team:
            continue

        # Select random odds scenario (simulates market uncertainty)
        odds = random.choice(odds_scenarios)

        matches_with_odds.append(
            {
                **match,
                **odds,
            }
        )

    return matches_with_odds


async def backtest_day(target_date: date) -> dict[str, Any]:
    """Run backtest for a single day."""
    logger.info(f"\n{'='*60}")
    logger.info(f"Backtesting {target_date}")
    logger.info(f"{'='*60}")

    # Fetch matches that were played on this date
    matches = await fetch_matches_for_date(target_date)

    if not matches:
        logger.warning(f"No finished matches found for {target_date}")
        return {
            "date": str(target_date),
            "matches": 0,
            "picks": 0,
            "won": 0,
            "lost": 0,
            "accuracy": 0.0,
        }

    # Add mock odds for value calculation
    # Note: In production, you'd want actual historical odds
    matches_with_odds = generate_mock_odds(matches)

    # Generate value bets using production code
    # Using lower edge threshold for backtesting to get more picks
    value_bets = find_value_bets(
        matches_with_odds,
        min_edge=0.05,  # 5% minimum edge
        max_bets=20,  # More bets for analysis
    )

    logger.info(f"Generated {len(value_bets)} value bets")

    # Check results for each pick
    results = {
        "date": str(target_date),
        "matches": len(matches),
        "picks": len(value_bets),
        "won": 0,
        "lost": 0,
        "void": 0,
        "details": [],
    }

    for bet in value_bets:
        # Get result from the match data (we already have scores from TheSportsDB)
        match_data = next(
            (
                m
                for m in matches
                if m.get("home_team") == bet.home_team and m.get("away_team") == bet.away_team
            ),
            None,
        )

        if match_data and match_data.get("home_score") is not None:
            home_score = match_data["home_score"]
            away_score = match_data["away_score"]
            outcome = determine_outcome(bet.best_bet, home_score, away_score)

            detail = {
                "match": f"{bet.home_team} vs {bet.away_team}",
                "pick": bet.best_bet,
                "odds": bet.odds,
                "edge": bet.edge_percent,
                "result": f"{home_score}-{away_score}",
                "outcome": outcome,
            }
            results["details"].append(detail)

            if outcome == "won":
                results["won"] += 1
                logger.info(
                    f"  ✓ {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - WON ({home_score}-{away_score})"
                )
            elif outcome == "lost":
                results["lost"] += 1
                logger.info(
                    f"  ✗ {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - LOST ({home_score}-{away_score})"
                )
            else:
                results["void"] += 1
                logger.info(
                    f"  - {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - VOID"
                )
        else:
            results["void"] += 1
            logger.warning(f"  ? {bet.home_team} vs {bet.away_team}: No result found")

        # Rate limit API calls
        await asyncio.sleep(0.5)

    # Calculate accuracy
    settled = results["won"] + results["lost"]
    results["accuracy"] = (results["won"] / settled * 100) if settled > 0 else 0.0

    return results


async def run_backtest(days: int = 7, stake: float = 10.0) -> None:
    """Run backtest for the specified number of days."""
    logger.info(f"Starting backtest for last {days} days (stake: €{stake:.2f} per bet)")
    logger.info("=" * 60)

    all_results = []
    total_picks = 0
    total_won = 0
    total_lost = 0
    total_void = 0

    # Process each day (starting from yesterday, going back)
    for day_offset in range(1, days + 1):
        target_date = date.today() - timedelta(days=day_offset)

        try:
            day_results = await backtest_day(target_date)
            all_results.append(day_results)

            total_picks += day_results["picks"]
            total_won += day_results["won"]
            total_lost += day_results["lost"]
            total_void += day_results["void"]

        except Exception as e:
            logger.error(f"Error processing {target_date}: {e}")
            continue

        # Rate limit between days
        await asyncio.sleep(1)

    # Print summary
    print("\n" + "=" * 60)
    print("BACKTEST SUMMARY")
    print("=" * 60)
    print(f"Period: {date.today() - timedelta(days=days)} to {date.today() - timedelta(days=1)}")
    print(f"Days analyzed: {len(all_results)}")
    print(f"Total picks: {total_picks}")
    print(f"Won: {total_won}")
    print(f"Lost: {total_lost}")
    print(f"Void: {total_void}")

    settled = total_won + total_lost
    accuracy = 0.0
    total_profit = 0.0
    total_staked = 0.0
    roi = 0.0
    avg_odds = 2.0

    if settled > 0:
        accuracy = total_won / settled * 100
        print(f"\nOverall Accuracy: {accuracy:.1f}% ({total_won}/{settled})")

        # Calculate actual profit/loss with real odds
        all_details = []
        for r in all_results:
            all_details.extend(r.get("details", []))

        if all_details:
            odds_list = [d["odds"] for d in all_details if d.get("odds")]
            if odds_list:
                avg_odds = sum(odds_list) / len(odds_list)

        # Calculate profit for each bet
        total_staked = settled * stake
        winnings = 0.0
        for r in all_results:
            for detail in r.get("details", []):
                if detail.get("outcome") == "won":
                    # Profit = stake * (odds - 1)
                    winnings += stake * detail["odds"]

        total_profit = winnings - total_staked
        roi = (total_profit / total_staked) * 100 if total_staked > 0 else 0

        print(f"Average Odds: {avg_odds:.2f}")

        # Money breakdown
        print(f"\n{'='*60}")
        print("PROFIT/LOSS BREAKDOWN")
        print(f"{'='*60}")
        print(f"Stake per bet:     €{stake:.2f}")
        print(f"Total staked:      €{total_staked:.2f} ({settled} bets)")
        print(f"Total returns:     €{winnings:.2f}")
        print(f"")
        if total_profit >= 0:
            print(f"NET PROFIT:        €{total_profit:.2f} ✓")
        else:
            print(f"NET LOSS:          €{abs(total_profit):.2f} ✗")
        print(f"ROI:               {roi:.1f}%")
    else:
        print("\nNo settled bets to calculate accuracy")

    # Print daily breakdown
    print("\n" + "-" * 60)
    print("DAILY BREAKDOWN")
    print("-" * 60)
    print(f"{'Date':<12} {'Picks':>6} {'Won':>5} {'Lost':>5} {'Accuracy':>10}")
    print("-" * 60)

    for result in sorted(all_results, key=lambda x: x["date"]):
        settled = result["won"] + result["lost"]
        acc = f"{result['accuracy']:.1f}%" if settled > 0 else "N/A"
        print(
            f"{result['date']:<12} {result['picks']:>6} {result['won']:>5} {result['lost']:>5} {acc:>10}"
        )

    # Save detailed results to JSON
    output_file = Path(__file__).parent / "backtest_results.json"
    with open(output_file, "w") as f:
        json.dump(
            {
                "summary": {
                    "period_start": str(date.today() - timedelta(days=days)),
                    "period_end": str(date.today() - timedelta(days=1)),
                    "total_picks": total_picks,
                    "won": total_won,
                    "lost": total_lost,
                    "void": total_void,
                    "accuracy": accuracy,
                    "stake_per_bet": stake,
                    "total_staked": total_staked,
                    "net_profit": total_profit,
                    "roi_percent": roi,
                    "avg_odds": avg_odds,
                },
                "daily_results": all_results,
            },
            f,
            indent=2,
        )

    print(f"\nDetailed results saved to: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="Backtest betting picks")
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of days to backtest (default: 7)",
    )
    parser.add_argument(
        "--stake",
        type=float,
        default=10.0,
        help="Stake per bet in euros (default: 10.0)",
    )
    args = parser.parse_args()

    asyncio.run(run_backtest(days=args.days, stake=args.stake))


if __name__ == "__main__":
    main()
