"""ESPN adapter for fetching sports news.

Uses ESPN's public API endpoints and RSS feeds (no authentication required).
Provides news articles about teams, players, and matches.
"""

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from cachetools import TTLCache
from defusedxml import ElementTree

logger = logging.getLogger(__name__)

# ESPN API endpoints
ESPN_API_BASE = "https://site.api.espn.com/apis/site/v2"
ESPN_RSS_BASE = "https://www.espn.com/espn/rss"

# Sport-specific endpoints
SPORT_ENDPOINTS = {
    "football": {
        "news": f"{ESPN_API_BASE}/sports/soccer/eng.1/news",  # Premier League
        "teams": f"{ESPN_API_BASE}/sports/soccer",
        "rss": f"{ESPN_RSS_BASE}/soccer/news",
    },
    "tennis": {
        "news": f"{ESPN_API_BASE}/sports/tennis/news",
        "rss": f"{ESPN_RSS_BASE}/tennis/news",
    },
}

# Additional football league endpoints
FOOTBALL_LEAGUE_ENDPOINTS = {
    "premier_league": f"{ESPN_API_BASE}/sports/soccer/eng.1/news",
    "la_liga": f"{ESPN_API_BASE}/sports/soccer/esp.1/news",
    "serie_a": f"{ESPN_API_BASE}/sports/soccer/ita.1/news",
    "bundesliga": f"{ESPN_API_BASE}/sports/soccer/ger.1/news",
    "ligue_1": f"{ESPN_API_BASE}/sports/soccer/fra.1/news",
    "champions_league": f"{ESPN_API_BASE}/sports/soccer/uefa.champions/news",
    "general": f"{ESPN_API_BASE}/sports/soccer/news",
}

# Request config
REQUEST_TIMEOUT = 10.0
USER_AGENT = "Mozilla/5.0 (compatible; SportsBetOptimizer/1.0)"

# Cache results for 30 minutes
_espn_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(maxsize=100, ttl=1800)


async def _fetch_espn_news(url: str) -> list[dict[str, Any]]:
    """
    Fetch news from ESPN API endpoint.

    Args:
        url: ESPN API endpoint URL

    Returns:
        List of news article dictionaries
    """
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                logger.debug(f"ESPN returned {response.status_code} for {url}")
                return []

            data = response.json()
            articles = []

            for article in data.get("articles", []):
                # Extract published date
                published = article.get("published", "")
                try:
                    pub_date = datetime.fromisoformat(published.replace("Z", "+00:00"))
                except (ValueError, AttributeError):
                    pub_date = datetime.now(timezone.utc)

                articles.append(
                    {
                        "headline": article.get("headline", ""),
                        "description": article.get("description", ""),
                        "url": article.get("links", {}).get("web", {}).get("href", ""),
                        "published": pub_date.isoformat(),
                        "source": "ESPN",
                        "categories": [
                            c.get("description", "") for c in article.get("categories", [])
                        ],
                    }
                )

            return articles

    except httpx.TimeoutException:
        logger.warning(f"ESPN timeout for {url}")
        return []
    except Exception as e:
        logger.error(f"ESPN fetch error: {e}")
        return []


async def _fetch_espn_rss(url: str) -> list[dict[str, Any]]:
    """
    Fetch news from ESPN RSS feed.

    Args:
        url: ESPN RSS feed URL

    Returns:
        List of news article dictionaries
    """
    headers = {
        "User-Agent": USER_AGENT,
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                logger.debug(f"ESPN RSS returned {response.status_code}")
                return []

            # Parse XML
            root = ElementTree.fromstring(response.text)
            articles = []

            for item in root.findall(".//item"):
                title = item.find("title")
                link = item.find("link")
                description = item.find("description")
                pub_date = item.find("pubDate")

                articles.append(
                    {
                        "headline": title.text if title is not None else "",
                        "description": description.text if description is not None else "",
                        "url": link.text if link is not None else "",
                        "published": pub_date.text if pub_date is not None else "",
                        "source": "ESPN",
                    }
                )

            return articles

    except httpx.TimeoutException:
        logger.warning("ESPN RSS timeout")
        return []
    except ElementTree.ParseError as e:
        logger.error(f"ESPN RSS parse error: {e}")
        return []
    except Exception as e:
        logger.error(f"ESPN RSS fetch error: {e}")
        return []


async def fetch_football_news(league: str = "general") -> list[dict[str, Any]]:
    """
    Fetch football news from ESPN.

    Args:
        league: League identifier (premier_league, la_liga, etc.)

    Returns:
        List of news articles
    """
    cache_key = f"football_news:{league}"

    if cache_key in _espn_cache:
        return _espn_cache[cache_key]

    url = FOOTBALL_LEAGUE_ENDPOINTS.get(league, FOOTBALL_LEAGUE_ENDPOINTS["general"])
    articles = await _fetch_espn_news(url)

    if not articles:
        # Fallback to RSS
        articles = await _fetch_espn_rss(SPORT_ENDPOINTS["football"]["rss"])

    _espn_cache[cache_key] = articles
    logger.info(f"Fetched {len(articles)} ESPN football news articles")

    return articles


async def fetch_tennis_news() -> list[dict[str, Any]]:
    """
    Fetch tennis news from ESPN.

    Returns:
        List of news articles
    """
    cache_key = "tennis_news"

    if cache_key in _espn_cache:
        return _espn_cache[cache_key]

    articles = await _fetch_espn_news(SPORT_ENDPOINTS["tennis"]["news"])

    if not articles:
        # Fallback to RSS
        articles = await _fetch_espn_rss(SPORT_ENDPOINTS["tennis"]["rss"])

    _espn_cache[cache_key] = articles
    logger.info(f"Fetched {len(articles)} ESPN tennis news articles")

    return articles


async def search_team_news(
    team_name: str,
    sport: str = "football",
) -> list[dict[str, Any]]:
    """
    Search for news about a specific team.

    Args:
        team_name: Team name to search for
        sport: "football" or "tennis"

    Returns:
        List of relevant news articles
    """
    cache_key = f"team_news:{team_name}:{sport}"

    if cache_key in _espn_cache:
        return _espn_cache[cache_key]

    # Fetch general sport news
    if sport == "football":
        all_news = await fetch_football_news("general")
    else:
        all_news = await fetch_tennis_news()

    # Filter for team mentions
    team_lower = team_name.lower()
    team_news = []

    for article in all_news:
        text = f"{article.get('headline', '')} {article.get('description', '')}".lower()
        if team_lower in text:
            team_news.append(article)

    _espn_cache[cache_key] = team_news
    logger.info(f"Found {len(team_news)} ESPN articles mentioning {team_name}")

    return team_news


async def search_match_news(
    team1: str,
    team2: str,
    sport: str = "football",
) -> list[dict[str, Any]]:
    """
    Search for news about a specific match.

    Args:
        team1: First team name
        team2: Second team name
        sport: "football" or "tennis"

    Returns:
        List of relevant news articles
    """
    cache_key = f"match_news:{team1}:{team2}:{sport}"

    if cache_key in _espn_cache:
        return _espn_cache[cache_key]

    # Fetch general sport news
    if sport == "football":
        all_news = await fetch_football_news("general")
    else:
        all_news = await fetch_tennis_news()

    # Filter for team mentions
    team1_lower = team1.lower()
    team2_lower = team2.lower()
    match_news = []

    for article in all_news:
        text = f"{article.get('headline', '')} {article.get('description', '')}".lower()
        # Article mentions both teams or "vs"
        if (
            (team1_lower in text and team2_lower in text)
            or (team1_lower in text and "vs" in text)
            or (team2_lower in text and "vs" in text)
        ):
            match_news.append(article)

    # Also include articles that mention either team
    for article in all_news:
        if article not in match_news:
            text = f"{article.get('headline', '')} {article.get('description', '')}".lower()
            if team1_lower in text or team2_lower in text:
                match_news.append(article)

    _espn_cache[cache_key] = match_news[:10]  # Limit to 10
    logger.info(f"Found {len(match_news)} ESPN articles about {team1} vs {team2}")

    return match_news[:10]


def extract_news_items(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Extract standardized news items from ESPN articles.

    Args:
        articles: Raw ESPN articles

    Returns:
        List of standardized news items
    """
    # Category keywords
    category_keywords = {
        "injury": ["injured", "injury", "out", "sidelined", "hamstring", "knee", "ankle"],
        "suspension": ["suspended", "red card", "ban", "suspension"],
        "lineup": ["starting", "lineup", "bench", "rotation", "rested"],
        "form": ["winning streak", "unbeaten", "poor form", "lost", "streak", "form"],
        "transfer": ["transfer", "signing", "deal", "contract", "move"],
    }

    # Sentiment keywords
    sentiment_keywords = {
        "negative": [
            "injured",
            "out",
            "doubt",
            "suspended",
            "poor",
            "struggling",
            "missing",
            "loss",
            "defeat",
        ],
        "positive": [
            "fit",
            "returns",
            "available",
            "confident",
            "strong",
            "back",
            "recovered",
            "win",
            "victory",
        ],
    }

    news_items = []

    for article in articles:
        headline = article.get("headline", "")
        description = article.get("description", "")
        text = f"{headline} {description}".lower()

        # Determine category
        category = "general"
        for cat, keywords in category_keywords.items():
            if any(kw in text for kw in keywords):
                category = cat
                break

        # Determine sentiment
        sentiment = "neutral"
        neg_count = sum(1 for kw in sentiment_keywords["negative"] if kw in text)
        pos_count = sum(1 for kw in sentiment_keywords["positive"] if kw in text)
        if neg_count > pos_count:
            sentiment = "negative"
        elif pos_count > neg_count:
            sentiment = "positive"

        news_items.append(
            {
                "headline": headline[:150],
                "source": "ESPN",
                "url": article.get("url", ""),
                "sentiment": sentiment,
                "category": category,
                "published": article.get("published", ""),
            }
        )

    return news_items


def clear_espn_cache() -> None:
    """Clear the ESPN cache (useful for testing)."""
    _espn_cache.clear()
