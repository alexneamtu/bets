"""Backtesting service for validating betting strategies."""

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    """Results from a backtest run."""

    start_date: date
    end_date: date
    total_bets: int
    wins: int
    losses: int
    pushes: int
    total_staked: float
    total_returned: float
    profit: float
    roi: float
    win_rate: float
    avg_odds: float

    def __str__(self) -> str:
        return (
            f"Backtest Results ({self.start_date} to {self.end_date}):\n"
            f"  Bets: {self.total_bets} ({self.wins}W-{self.losses}L-{self.pushes}P)\n"
            f"  Win Rate: {self.win_rate:.1%}\n"
            f"  ROI: {self.roi:.1%}\n"
            f"  Profit: {self.profit:.2f}\n"
        )


def run_backtest(
    historical_picks: list[dict[str, Any]],
    initial_bankroll: float = 1000.0,
) -> BacktestResult:
    """
    Run backtest on historical picks.

    Args:
        historical_picks: List of picks with date, odds, stake, result
        initial_bankroll: Starting bankroll for simulation

    Returns:
        BacktestResult with performance metrics
    """
    if not historical_picks:
        return BacktestResult(
            start_date=date.today(),
            end_date=date.today(),
            total_bets=0,
            wins=0,
            losses=0,
            pushes=0,
            total_staked=0,
            total_returned=0,
            profit=0,
            roi=0,
            win_rate=0,
            avg_odds=0,
        )

    wins = 0
    losses = 0
    pushes = 0
    total_staked = 0.0
    total_returned = 0.0
    total_odds = 0.0

    for pick in historical_picks:
        stake = pick.get("stake", 10.0)
        odds = pick.get("odds", 1.0)
        result = pick.get("result", "pending")

        total_staked += stake
        total_odds += odds

        if result == "won":
            wins += 1
            total_returned += stake * odds
        elif result == "lost":
            losses += 1
            total_returned += 0
        else:  # push/void
            pushes += 1
            total_returned += stake  # Return stake on push

    total_bets = wins + losses + pushes
    profit = total_returned - total_staked
    roi = profit / total_staked if total_staked > 0 else 0
    win_rate = wins / (wins + losses) if (wins + losses) > 0 else 0
    avg_odds = total_odds / total_bets if total_bets > 0 else 0

    # Parse dates
    date_values: list[date] = []
    for pick in historical_picks:
        date_val = pick.get("date")
        if date_val:
            if isinstance(date_val, str):
                date_values.append(date.fromisoformat(date_val))
            elif isinstance(date_val, date):
                date_values.append(date_val)

    start_date_result = min(date_values) if date_values else date.today()
    end_date_result = max(date_values) if date_values else date.today()

    return BacktestResult(
        start_date=start_date_result,
        end_date=end_date_result,
        total_bets=total_bets,
        wins=wins,
        losses=losses,
        pushes=pushes,
        total_staked=total_staked,
        total_returned=total_returned,
        profit=profit,
        roi=roi,
        win_rate=win_rate,
        avg_odds=avg_odds,
    )
