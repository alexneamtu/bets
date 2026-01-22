"""Transfermarkt adapter for fetching team injuries and squad information.

Uses Transfermarkt's website data via web scraping.
Provides injury data, squad depth, and player availability information.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from bs4 import BeautifulSoup
from cachetools import TTLCache

logger = logging.getLogger(__name__)

# Transfermarkt base URLs
TM_BASE_URL = "https://www.transfermarkt.com"

# Type alias for cache values (can be list of injuries or dict with home/away)
CacheValue = list[dict[str, Any]] | dict[str, list[dict[str, Any]]]

# Known team slugs and IDs for common leagues
# Format: "team_name_normalized": ("slug", "team_id")
TEAM_MAPPINGS: dict[str, tuple[str, str]] = {
    # Premier League
    "manchester united": ("manchester-united", "985"),
    "manchester city": ("manchester-city", "281"),
    "liverpool": ("fc-liverpool", "31"),
    "chelsea": ("fc-chelsea", "631"),
    "arsenal": ("fc-arsenal", "11"),
    "tottenham": ("tottenham-hotspur", "148"),
    # La Liga
    "real madrid": ("real-madrid", "418"),
    "barcelona": ("fc-barcelona", "131"),
    "atletico madrid": ("atletico-madrid", "13"),
    # Serie A
    "juventus": ("juventus-fc", "506"),
    "inter": ("inter-milan", "46"),
    "ac milan": ("ac-milan", "5"),
    # Bundesliga
    "bayern munich": ("bayern-munich", "27"),
    "borussia dortmund": ("borussia-dortmund", "16"),
    # Romanian League
    "fcsb": ("fcsb", "5765"),
    "cfr cluj": ("cfr-1907-cluj", "5773"),
    "dinamo bucuresti": ("fc-dinamo-bucurest", "5768"),
    "rapid bucuresti": ("rapid-bucuresti", "5780"),
    "universitatea craiova": ("cs-universitatea-craiova", "14426"),
}

# Request config
REQUEST_TIMEOUT = 15.0
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

# Cache results for 2 hours (injury data doesn't change frequently)
_tm_cache: TTLCache[str, CacheValue] = TTLCache(maxsize=100, ttl=7200)


def _normalize_team_name(name: str) -> str:
    """Normalize team name for matching."""
    import unicodedata

    # Remove accents
    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))

    # Lowercase and strip
    normalized = normalized.lower().strip()

    # Remove common suffixes
    suffixes = [" fc", " sc", " cf", " ac", " afc", " united", " city"]
    for suffix in suffixes:
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)].strip()

    return normalized


def _find_team_mapping(team_name: str) -> Optional[tuple[str, str]]:
    """Find Transfermarkt team slug and ID for a team name."""
    normalized = _normalize_team_name(team_name)

    # Direct match
    if normalized in TEAM_MAPPINGS:
        return TEAM_MAPPINGS[normalized]

    # Partial match
    for key, value in TEAM_MAPPINGS.items():
        if normalized in key or key in normalized:
            return value

    return None


async def _fetch_team_page(team_slug: str, team_id: str, page_type: str = "injuries") -> str:
    """
    Fetch a team page from Transfermarkt.

    Args:
        team_slug: Team URL slug
        team_id: Team ID
        page_type: "injuries", "squad", or "news"

    Returns:
        HTML content
    """
    if page_type == "injuries":
        url = f"{TM_BASE_URL}/{team_slug}/sperren-und-verletzungen/verein/{team_id}"
    elif page_type == "squad":
        url = f"{TM_BASE_URL}/{team_slug}/startseite/verein/{team_id}"
    else:
        url = f"{TM_BASE_URL}/{team_slug}/news/verein/{team_id}"

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, headers=headers, follow_redirects=True)

            if response.status_code != 200:
                logger.debug(f"Transfermarkt returned {response.status_code} for {url}")
                return ""

            return response.text

    except httpx.TimeoutException:
        logger.warning(f"Transfermarkt timeout for {url}")
        return ""
    except Exception as e:
        logger.error(f"Transfermarkt fetch error: {e}")
        return ""


def _parse_injuries_page(html: str, team_name: str) -> list[dict[str, Any]]:
    """
    Parse injuries from Transfermarkt team injuries page.

    Args:
        html: Raw HTML content
        team_name: Team name for reference

    Returns:
        List of injury dictionaries
    """
    if not html:
        return []

    injuries = []

    try:
        soup = BeautifulSoup(html, "html.parser")

        # Find injury table rows
        injury_rows = soup.select("table.items tbody tr")

        for row in injury_rows:
            try:
                # Player name
                player_cell = row.select_one("td.hauptlink a")
                if not player_cell:
                    continue
                player_name = player_cell.get_text(strip=True)

                # Position
                position_cell = row.select_one("td.posrela")
                position = position_cell.get_text(strip=True) if position_cell else "Unknown"

                # Injury type
                injury_cells = row.select("td")
                injury_type = "Unknown injury"
                expected_return = "Unknown"

                for cell in injury_cells:
                    text = cell.get_text(strip=True)
                    # Look for injury description
                    if any(
                        word in text.lower()
                        for word in ["injury", "strain", "fracture", "ligament"]
                    ):
                        injury_type = text
                    # Look for date
                    if re.match(r"\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}", text):
                        expected_return = text

                injuries.append(
                    {
                        "player": player_name,
                        "position": position,
                        "injury_type": injury_type,
                        "expected_return": expected_return,
                        "team": team_name,
                        "source": "Transfermarkt",
                    }
                )

            except Exception as e:
                logger.debug(f"Failed to parse injury row: {e}")
                continue

        logger.info(f"Parsed {len(injuries)} injuries for {team_name}")

    except Exception as e:
        logger.error(f"Failed to parse injuries page: {e}")

    return injuries


async def fetch_team_injuries(team_name: str) -> list[dict[str, Any]]:
    """
    Fetch current injuries for a team.

    Args:
        team_name: Team name

    Returns:
        List of injury dictionaries
    """
    cache_key = f"injuries:{_normalize_team_name(team_name)}"

    if cache_key in _tm_cache:
        cached = _tm_cache[cache_key]
        # Cache stores list for single team injuries
        if isinstance(cached, list):
            return cached
        return []

    mapping = _find_team_mapping(team_name)

    if not mapping:
        logger.info(f"No Transfermarkt mapping for team: {team_name}")
        return []

    team_slug, team_id = mapping
    html = await _fetch_team_page(team_slug, team_id, "injuries")
    injuries = _parse_injuries_page(html, team_name)

    _tm_cache[cache_key] = injuries
    return injuries


async def fetch_match_injuries(
    home_team: str,
    away_team: str,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch injuries for both teams in a match.

    Args:
        home_team: Home team name
        away_team: Away team name

    Returns:
        Dictionary with injuries for each team
    """
    cache_key = (
        f"match_injuries:{_normalize_team_name(home_team)}:{_normalize_team_name(away_team)}"
    )

    if cache_key in _tm_cache:
        cached = _tm_cache[cache_key]
        # Cache stores dict for match injuries
        if isinstance(cached, dict):
            return cached
        return {"home": [], "away": []}

    home_injuries = await fetch_team_injuries(home_team)
    away_injuries = await fetch_team_injuries(away_team)

    result = {
        "home": home_injuries,
        "away": away_injuries,
    }

    _tm_cache[cache_key] = result
    logger.info(
        f"Fetched injuries: {len(home_injuries)} for {home_team}, "
        f"{len(away_injuries)} for {away_team}"
    )

    return result


def extract_injury_news(injuries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Convert injury data to news items format.

    Args:
        injuries: List of injury dictionaries

    Returns:
        List of news items
    """
    news_items = []

    for injury in injuries:
        player = injury.get("player", "Unknown")
        team = injury.get("team", "Unknown")
        injury_type = injury.get("injury_type", "injury")
        expected_return = injury.get("expected_return", "unknown")

        headline = f"{player} ({team}) out with {injury_type}"
        if expected_return != "Unknown":
            headline += f", expected return: {expected_return}"

        news_items.append(
            {
                "headline": headline,
                "source": "Transfermarkt",
                "url": "",  # Could construct URL if we have player ID
                "sentiment": "negative",
                "category": "injury",
                "details": f"Position: {injury.get('position', 'Unknown')}",
            }
        )

    return news_items


def summarize_injuries(injuries: dict[str, list[dict[str, Any]]]) -> str:
    """
    Create a summary of injuries for both teams.

    Args:
        injuries: Dictionary with home and away team injuries

    Returns:
        Summary string
    """
    home_injuries = injuries.get("home", [])
    away_injuries = injuries.get("away", [])

    parts = []

    if home_injuries:
        home_players = ", ".join(i["player"] for i in home_injuries[:3])
        if len(home_injuries) > 3:
            home_players += f" (+{len(home_injuries) - 3} more)"
        parts.append(f"Home missing: {home_players}")

    if away_injuries:
        away_players = ", ".join(i["player"] for i in away_injuries[:3])
        if len(away_injuries) > 3:
            away_players += f" (+{len(away_injuries) - 3} more)"
        parts.append(f"Away missing: {away_players}")

    if not parts:
        return "No significant injuries reported"

    return "; ".join(parts)


def clear_tm_cache() -> None:
    """Clear the Transfermarkt cache (useful for testing)."""
    _tm_cache.clear()
