"""Service for storing and retrieving ticket results."""

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.models.match import TicketResult

logger = logging.getLogger(__name__)

# Results file location
RESULTS_DIR = Path(settings.data_dir if hasattr(settings, "data_dir") else "/tmp")
RESULTS_FILE = RESULTS_DIR / "ticket_results.json"


def _load_results() -> list[dict[str, Any]]:
    """Load results from file."""
    if not RESULTS_FILE.exists():
        return []
    try:
        with open(RESULTS_FILE) as f:
            data: list[dict[str, Any]] = json.load(f)
            return data
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"Failed to load ticket results: {e}")
        return []


def _save_results(results: list[dict[str, Any]]) -> None:
    """Save results to file."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_FILE, "w") as f:
        json.dump(results, f, indent=2, default=str)


def save_ticket_result(
    ticket_date: date,
    ticket_type: str,
    selections_won: int,
    selections_total: int,
    combined_odds: float,
    stake_ron: float,
    profit_ron: float,
) -> None:
    """Save a ticket result."""
    results = _load_results()

    result = {
        "date": ticket_date.isoformat(),
        "ticket_type": ticket_type,
        "selections_won": selections_won,
        "selections_total": selections_total,
        "combined_odds": combined_odds,
        "stake_ron": stake_ron,
        "profit_ron": profit_ron,
        "won": (ticket_type == "accumulator" and selections_won == selections_total)
        or (ticket_type == "system" and selections_won >= 2),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }

    # Check if result for this date/type already exists
    for i, r in enumerate(results):
        if r["date"] == result["date"] and r["ticket_type"] == result["ticket_type"]:
            results[i] = result
            _save_results(results)
            logger.info(f"Updated ticket result for {ticket_date} ({ticket_type})")
            return

    results.append(result)
    _save_results(results)
    logger.info(f"Saved ticket result for {ticket_date} ({ticket_type})")


def get_ticket_results(limit: int = 30) -> list[TicketResult]:
    """Get recent ticket results."""
    results = _load_results()

    # Sort by date descending
    results.sort(key=lambda x: x["date"], reverse=True)

    # Take most recent
    recent = results[:limit]

    return [
        TicketResult(
            date=r["date"],
            ticket_type=r["ticket_type"],
            selections_won=r["selections_won"],
            selections_total=r["selections_total"],
            combined_odds=r["combined_odds"],
            stake_ron=r["stake_ron"],
            profit_ron=r["profit_ron"],
            won=r["won"],
        )
        for r in recent
    ]


def get_ticket_stats() -> dict[str, Any]:
    """Get aggregate ticket statistics."""
    results = _load_results()

    if not results:
        return {
            "total_tickets": 0,
            "won_tickets": 0,
            "win_rate": 0.0,
            "total_staked": 0.0,
            "total_profit": 0.0,
            "roi": 0.0,
        }

    total = len(results)
    won = sum(1 for r in results if r["won"])
    total_staked = sum(r["stake_ron"] for r in results)
    total_profit = sum(r["profit_ron"] for r in results)

    return {
        "total_tickets": total,
        "won_tickets": won,
        "win_rate": round((won / total) * 100, 1) if total > 0 else 0.0,
        "total_staked": round(total_staked, 2),
        "total_profit": round(total_profit, 2),
        "roi": round((total_profit / total_staked) * 100, 1) if total_staked > 0 else 0.0,
    }
