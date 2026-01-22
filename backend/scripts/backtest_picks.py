#!/usr/bin/env python3
"""
Backtest script to evaluate pick accuracy over the last 7 days.

Uses the actual production code to:
1. Generate picks for historical matches
2. Fetch actual results
3. Calculate accuracy metrics

Usage:
    python scripts/backtest_picks.py [--days 7]
"""

import argparse
import asyncio
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.adapters.sofascore_adapter import fetch_football_matches
from app.jobs.results_checker_job import (
    fetch_match_result,
    determine_outcome,
)
from app.services.value_filter_service import find_value_bets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def fetch_matches_for_date(target_date: date) -> list[dict[str, Any]]:
    """Fetch matches that occurred on a specific date."""
    # Fetch from SofaScore (or fallback sources)
    matches = await fetch_football_matches(target_date=target_date, days_ahead=1)

    # Filter to only finished matches
    finished = [m for m in matches if m.get("status") == "finished"]
    logger.info(f"Found {len(finished)} finished matches for {target_date}")

    return finished


async def get_match_result(
    home_team: str,
    away_team: str,
    match_date: date,
) -> dict[str, Any] | None:
    """Get the actual result for a match."""
    result = await fetch_match_result(home_team, away_team, match_date)
    if result and result.get("status") == "FINISHED":
        return result
    return None


def generate_mock_odds(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Generate approximate odds based on historical scores.

    For backtesting, we estimate what the pre-match odds might have been
    based on team strength indicators. This is an approximation since
    we don't have historical odds data.
    """
    matches_with_odds = []

    for match in matches:
        home_team = match.get("home_team", "")
        away_team = match.get("away_team", "")

        # Skip if no team names
        if not home_team or not away_team:
            continue

        # Generate reasonable odds (this is approximate)
        # In reality, you'd want historical odds data
        # Using typical market odds distribution
        matches_with_odds.append({
            **match,
            "home_win_odds": 2.0,  # Approximate
            "draw_odds": 3.3,
            "away_win_odds": 3.5,
        })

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
        max_bets=20,    # More bets for analysis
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
        # Get actual result
        match_result = await get_match_result(
            bet.home_team,
            bet.away_team,
            target_date,
        )

        if not match_result:
            # Try to get from the match data itself
            match_data = next(
                (m for m in matches
                 if m.get("home_team") == bet.home_team
                 and m.get("away_team") == bet.away_team),
                None
            )
            if match_data and match_data.get("home_score") is not None:
                match_result = {
                    "home_score": match_data["home_score"],
                    "away_score": match_data["away_score"],
                    "status": "FINISHED",
                }

        if match_result:
            home_score = match_result.get("home_score")
            away_score = match_result.get("away_score")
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
                logger.info(f"  ✓ {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - WON ({home_score}-{away_score})")
            elif outcome == "lost":
                results["lost"] += 1
                logger.info(f"  ✗ {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - LOST ({home_score}-{away_score})")
            else:
                results["void"] += 1
                logger.info(f"  - {bet.home_team} vs {bet.away_team}: {bet.best_bet} @ {bet.odds:.2f} - VOID")
        else:
            results["void"] += 1
            logger.warning(f"  ? {bet.home_team} vs {bet.away_team}: No result found")

        # Rate limit API calls
        await asyncio.sleep(0.5)

    # Calculate accuracy
    settled = results["won"] + results["lost"]
    results["accuracy"] = (results["won"] / settled * 100) if settled > 0 else 0.0

    return results


async def run_backtest(days: int = 7) -> None:
    """Run backtest for the specified number of days."""
    logger.info(f"Starting backtest for last {days} days")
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
    if settled > 0:
        accuracy = total_won / settled * 100
        print(f"\nOverall Accuracy: {accuracy:.1f}% ({total_won}/{settled})")

        # Calculate theoretical ROI if betting flat stakes
        # Assuming average odds of 2.0 for simplicity
        avg_odds = 2.0
        if all_results:
            all_details = []
            for r in all_results:
                all_details.extend(r.get("details", []))
            if all_details:
                odds_list = [d["odds"] for d in all_details if d.get("odds")]
                if odds_list:
                    avg_odds = sum(odds_list) / len(odds_list)

        # ROI = (wins * avg_odds - total_bets) / total_bets * 100
        roi = ((total_won * avg_odds) - settled) / settled * 100 if settled > 0 else 0
        print(f"Average Odds: {avg_odds:.2f}")
        print(f"Theoretical ROI: {roi:.1f}%")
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
        print(f"{result['date']:<12} {result['picks']:>6} {result['won']:>5} {result['lost']:>5} {acc:>10}")

    # Save detailed results to JSON
    output_file = Path(__file__).parent / "backtest_results.json"
    with open(output_file, "w") as f:
        json.dump({
            "summary": {
                "period_start": str(date.today() - timedelta(days=days)),
                "period_end": str(date.today() - timedelta(days=1)),
                "total_picks": total_picks,
                "won": total_won,
                "lost": total_lost,
                "void": total_void,
                "accuracy": accuracy if settled > 0 else 0,
            },
            "daily_results": all_results,
        }, f, indent=2)

    print(f"\nDetailed results saved to: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="Backtest betting picks")
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of days to backtest (default: 7)",
    )
    args = parser.parse_args()

    asyncio.run(run_backtest(days=args.days))


if __name__ == "__main__":
    main()
