"""SofaScore predictions adapter.

Fetches community voting/prediction data from SofaScore for matches.
No rate limits since we already use SofaScore for match data.
"""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

SOFASCORE_API_BASE = "https://api.sofascore.com/api/v1"
REQUEST_TIMEOUT = 10.0

# Headers to mimic browser request
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://www.sofascore.com/",
}


async def fetch_match_votes(event_id: int) -> dict[str, Any] | None:
    """
    Fetch community vote percentages for a match.

    Args:
        event_id: SofaScore event ID

    Returns:
        Vote data with home/draw/away percentages, or None if not available
    """
    url = f"{SOFASCORE_API_BASE}/event/{event_id}/votes"

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, headers=HEADERS)

            if response.status_code != 200:
                return None

            data = response.json()
            vote = data.get("vote", {})

            if not vote:
                return None

            # Extract vote percentages
            vote1 = vote.get("vote1", 0)  # Home win
            vote2 = vote.get("vote2", 0)  # Away win
            vote_x = vote.get("voteX", 0)  # Draw
            total = vote1 + vote2 + vote_x

            if total == 0:
                return None

            return {
                "home_percent": round(vote1 / total * 100, 1),
                "draw_percent": round(vote_x / total * 100, 1),
                "away_percent": round(vote2 / total * 100, 1),
                "total_votes": total,
                "source": "SofaScore Community",
            }

    except Exception as e:
        logger.debug(f"Failed to fetch SofaScore votes for event {event_id}: {e}")
        return None


async def fetch_match_predictions(event_id: int) -> list[dict[str, Any]]:
    """
    Fetch predictions for a match from SofaScore community votes.

    Converts vote percentages into tipster predictions.

    Args:
        event_id: SofaScore event ID

    Returns:
        List of prediction dicts compatible with TipsterPrediction
    """
    votes = await fetch_match_votes(event_id)

    if not votes:
        return []

    predictions = []

    # Determine the community favorite
    home_pct = votes["home_percent"]
    draw_pct = votes["draw_percent"]
    away_pct = votes["away_percent"]

    # Only add prediction if there's a clear favorite (>40%)
    if home_pct >= 40:
        predictions.append(
            {
                "source": "SofaScore Community",
                "prediction": "Home Win",
                "confidence": "high" if home_pct >= 60 else "medium",
                "reasoning": f"{home_pct}% of {votes['total_votes']} fans predict home win",
            }
        )
    elif away_pct >= 40:
        predictions.append(
            {
                "source": "SofaScore Community",
                "prediction": "Away Win",
                "confidence": "high" if away_pct >= 60 else "medium",
                "reasoning": f"{away_pct}% of {votes['total_votes']} fans predict away win",
            }
        )
    elif draw_pct >= 35:
        predictions.append(
            {
                "source": "SofaScore Community",
                "prediction": "Draw",
                "confidence": "medium",
                "reasoning": f"{draw_pct}% of {votes['total_votes']} fans predict draw",
            }
        )

    return predictions


async def fetch_match_h2h_stats(event_id: int) -> dict[str, Any] | None:
    """
    Fetch head-to-head statistics for a match.

    Args:
        event_id: SofaScore event ID

    Returns:
        H2H stats dict or None
    """
    url = f"{SOFASCORE_API_BASE}/event/{event_id}/h2h/events"

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, headers=HEADERS)

            if response.status_code != 200:
                return None

            data = response.json()
            events = data.get("events", [])

            if not events:
                return None

            # Analyze last 5 meetings
            home_wins = 0
            draws = 0
            away_wins = 0

            for event in events[:5]:
                home_score = event.get("homeScore", {}).get("current", 0)
                away_score = event.get("awayScore", {}).get("current", 0)

                if home_score > away_score:
                    home_wins += 1
                elif home_score < away_score:
                    away_wins += 1
                else:
                    draws += 1

            return {
                "matches_analyzed": len(events[:5]),
                "home_wins": home_wins,
                "draws": draws,
                "away_wins": away_wins,
                "source": "SofaScore H2H",
            }

    except Exception as e:
        logger.debug(f"Failed to fetch H2H stats for event {event_id}: {e}")
        return None
