"""Reddit adapter for fetching sports news and predictions.

Uses Reddit's public JSON API (no authentication required for read-only).
Fetches posts from sports subreddits like r/soccer, r/soccerbetting, r/tennis.
"""

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from cachetools import TTLCache

logger = logging.getLogger(__name__)

# Reddit JSON API endpoints (no auth required)
REDDIT_BASE_URL = "https://www.reddit.com"

# Sports subreddits to search (reduced to avoid rate limits)
FOOTBALL_SUBREDDITS = [
    "soccerbetting",  # Most relevant for predictions
    "soccer",
]
TENNIS_SUBREDDITS = [
    "tennisbetting",
]

# Request config
REQUEST_TIMEOUT = 10.0
USER_AGENT = "Mozilla/5.0 (compatible; SportsBetOptimizer/1.0)"

# Cache results for 15 minutes
_reddit_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(maxsize=200, ttl=900)

# Rate limit tracking
_reddit_rate_limited = False
_reddit_rate_limited_at: datetime | None = None
REDDIT_RATE_LIMIT_COOLDOWN_MINUTES = 10


def is_reddit_rate_limited() -> bool:
    """Check if Reddit is currently rate limited."""
    global _reddit_rate_limited, _reddit_rate_limited_at
    if not _reddit_rate_limited:
        return False
    if _reddit_rate_limited_at is None:
        return False
    elapsed = (datetime.now(timezone.utc) - _reddit_rate_limited_at).total_seconds() / 60
    if elapsed > REDDIT_RATE_LIMIT_COOLDOWN_MINUTES:
        _reddit_rate_limited = False
        _reddit_rate_limited_at = None
        logger.info("Reddit rate limit cooldown expired")
        return False
    return True


def _mark_reddit_rate_limited() -> None:
    """Mark Reddit as rate limited."""
    global _reddit_rate_limited, _reddit_rate_limited_at
    if not _reddit_rate_limited:
        _reddit_rate_limited = True
        _reddit_rate_limited_at = datetime.now(timezone.utc)
        logger.warning(
            f"Reddit rate limited, skipping for {REDDIT_RATE_LIMIT_COOLDOWN_MINUTES} minutes"
        )


def reset_reddit_rate_limit() -> None:
    """Reset Reddit rate limit tracking."""
    global _reddit_rate_limited, _reddit_rate_limited_at
    _reddit_rate_limited = False
    _reddit_rate_limited_at = None


async def _fetch_subreddit_posts(
    subreddit: str,
    query: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """
    Fetch posts from a subreddit matching a search query.

    Args:
        subreddit: Subreddit name (without r/)
        query: Search query
        limit: Maximum number of posts to fetch

    Returns:
        List of post data dictionaries
    """
    # Skip if Reddit is rate limited
    if is_reddit_rate_limited():
        return []

    url = f"{REDDIT_BASE_URL}/r/{subreddit}/search.json"
    params = {
        "q": query,
        "restrict_sr": "true",  # Restrict to this subreddit
        "sort": "relevance",
        "t": "week",  # Time filter: last week
        "limit": str(limit),
    }

    headers = {
        "User-Agent": USER_AGENT,
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(url, params=params, headers=headers)

            if response.status_code == 429:
                _mark_reddit_rate_limited()
                return []

            if response.status_code != 200:
                logger.debug(f"Reddit returned {response.status_code} for r/{subreddit}")
                return []

            data = response.json()
            posts = []

            for child in data.get("data", {}).get("children", []):
                post = child.get("data", {})
                if post:
                    posts.append(
                        {
                            "title": post.get("title", ""),
                            "selftext": post.get("selftext", "")[:500],  # Truncate long texts
                            "score": post.get("score", 0),
                            "num_comments": post.get("num_comments", 0),
                            "url": f"https://reddit.com{post.get('permalink', '')}",
                            "created_utc": post.get("created_utc", 0),
                            "subreddit": subreddit,
                            "upvote_ratio": post.get("upvote_ratio", 0.5),
                        }
                    )

            return posts

    except httpx.TimeoutException:
        logger.warning(f"Reddit timeout for r/{subreddit}")
        return []
    except Exception as e:
        logger.error(f"Reddit fetch error for r/{subreddit}: {e}")
        return []


async def fetch_match_posts(
    team1: str,
    team2: str,
    sport: str = "football",
) -> list[dict[str, Any]]:
    """
    Fetch Reddit posts about a specific match.

    Args:
        team1: First team/player name
        team2: Second team/player name
        sport: "football" or "tennis"

    Returns:
        List of relevant posts sorted by relevance (score * upvote_ratio)
    """
    cache_key = f"match:{team1}:{team2}:{sport}"

    if cache_key in _reddit_cache:
        return _reddit_cache[cache_key]

    subreddits = FOOTBALL_SUBREDDITS if sport == "football" else TENNIS_SUBREDDITS

    # Create search queries
    queries = [
        f"{team1} vs {team2}",
        f"{team1} {team2}",
    ]

    all_posts: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for subreddit in subreddits[:3]:  # Limit to top 3 subreddits to avoid rate limits
        for query in queries:
            posts = await _fetch_subreddit_posts(subreddit, query, limit=5)

            for post in posts:
                if post["url"] not in seen_urls:
                    seen_urls.add(post["url"])
                    all_posts.append(post)

    # Sort by relevance score (upvotes * upvote_ratio)
    all_posts.sort(key=lambda p: p["score"] * p["upvote_ratio"], reverse=True)

    # Keep top 10
    result = all_posts[:10]

    _reddit_cache[cache_key] = result
    logger.info(f"Fetched {len(result)} Reddit posts for {team1} vs {team2}")

    return result


async def fetch_predictions_posts(
    team1: str,
    team2: str,
    sport: str = "football",
) -> list[dict[str, Any]]:
    """
    Fetch Reddit posts specifically about betting predictions.

    Args:
        team1: First team/player name
        team2: Second team/player name
        sport: "football" or "tennis"

    Returns:
        List of prediction-related posts
    """
    cache_key = f"predictions:{team1}:{team2}:{sport}"

    if cache_key in _reddit_cache:
        return _reddit_cache[cache_key]

    # Search in betting-specific subreddits
    betting_subreddits = ["soccerbetting"] if sport == "football" else ["tennisbetting"]

    queries = [
        f"{team1} vs {team2} prediction",
        f"{team1} {team2} tips",
        f"{team1} {team2} bet",
    ]

    all_posts: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for subreddit in betting_subreddits:
        for query in queries:
            posts = await _fetch_subreddit_posts(subreddit, query, limit=5)

            for post in posts:
                if post["url"] not in seen_urls:
                    seen_urls.add(post["url"])
                    all_posts.append(post)

    # Sort by score and recency
    now = datetime.now(timezone.utc).timestamp()
    all_posts.sort(
        key=lambda p: p["score"] * (1 + 0.1 / (1 + (now - p["created_utc"]) / 86400)), reverse=True
    )

    result = all_posts[:10]

    _reddit_cache[cache_key] = result
    logger.info(f"Fetched {len(result)} Reddit prediction posts for {team1} vs {team2}")

    return result


async def fetch_injury_news(
    team: str,
    sport: str = "football",
) -> list[dict[str, Any]]:
    """
    Fetch Reddit posts about team injuries.

    Args:
        team: Team name
        sport: "football" or "tennis"

    Returns:
        List of injury-related posts
    """
    cache_key = f"injury:{team}:{sport}"

    if cache_key in _reddit_cache:
        return _reddit_cache[cache_key]

    subreddits = FOOTBALL_SUBREDDITS[:2] if sport == "football" else TENNIS_SUBREDDITS[:1]

    queries = [
        f"{team} injury",
        f"{team} injured",
        f"{team} out",
    ]

    all_posts: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for subreddit in subreddits:
        for query in queries:
            posts = await _fetch_subreddit_posts(subreddit, query, limit=3)

            for post in posts:
                if post["url"] not in seen_urls:
                    seen_urls.add(post["url"])
                    all_posts.append(post)

    # Sort by recency and score
    now = datetime.now(timezone.utc).timestamp()
    all_posts.sort(
        key=lambda p: p["score"] * (1 + 0.5 / (1 + (now - p["created_utc"]) / 86400)), reverse=True
    )

    result = all_posts[:5]

    _reddit_cache[cache_key] = result
    logger.info(f"Fetched {len(result)} Reddit injury posts for {team}")

    return result


def extract_predictions_from_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Extract betting predictions from Reddit post titles and text.

    Uses simple keyword matching to identify predictions.

    Args:
        posts: List of Reddit posts

    Returns:
        List of extracted predictions
    """
    predictions = []

    prediction_keywords = {
        "home win": "Home Win",
        "home to win": "Home Win",
        "away win": "Away Win",
        "away to win": "Away Win",
        "draw": "Draw",
        "over 2.5": "Over 2.5",
        "under 2.5": "Under 2.5",
        "btts": "BTTS",
        "both teams to score": "BTTS",
    }

    confidence_signals = {
        "high": ["confident", "lock", "sure", "banker", "definitely"],
        "medium": ["think", "expect", "should", "likely"],
        "low": ["maybe", "might", "possibly", "uncertain"],
    }

    for post in posts:
        text = f"{post['title']} {post['selftext']}".lower()

        for keyword, prediction in prediction_keywords.items():
            if keyword in text:
                # Determine confidence from text
                confidence = "medium"
                for conf_level, signals in confidence_signals.items():
                    if any(signal in text for signal in signals):
                        confidence = conf_level
                        break

                predictions.append(
                    {
                        "source": f"Reddit r/{post['subreddit']}",
                        "prediction": prediction,
                        "confidence": confidence,
                        "reasoning": post["title"][:100],
                        "url": post["url"],
                        "score": post["score"],
                    }
                )
                break  # One prediction per post

    return predictions


def extract_news_from_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Extract news items from Reddit posts.

    Args:
        posts: List of Reddit posts

    Returns:
        List of news items
    """
    news_items = []

    category_keywords = {
        "injury": ["injured", "injury", "out", "sidelined", "hamstring", "knee"],
        "suspension": ["suspended", "red card", "ban", "suspension"],
        "lineup": ["starting", "lineup", "bench", "rotation", "rested"],
        "form": ["winning streak", "unbeaten", "poor form", "lost", "streak"],
    }

    sentiment_keywords = {
        "negative": ["injured", "out", "doubt", "suspended", "poor", "struggling", "missing"],
        "positive": ["fit", "returns", "available", "confident", "strong", "back", "recovered"],
    }

    for post in posts:
        text = f"{post['title']} {post['selftext']}".lower()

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
                "headline": post["title"][:150],
                "source": f"Reddit r/{post['subreddit']}",
                "url": post["url"],
                "sentiment": sentiment,
                "category": category,
                "score": post["score"],
            }
        )

    return news_items


def clear_reddit_cache() -> None:
    """Clear the Reddit cache (useful for testing)."""
    _reddit_cache.clear()
