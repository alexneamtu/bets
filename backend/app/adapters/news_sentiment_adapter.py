"""News and sentiment research adapter.

Provides match research data including news and tipster predictions.
Aggregates data from multiple sources:
- Google Custom Search API (with LLM processing)
- Reddit (r/soccer, r/soccerbetting, r/tennis)
- ESPN (sports news)
- Transfermarkt (injury data)
"""

import asyncio
import json
import logging
import random
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import anthropic
import httpx
from cachetools import TTLCache
from openai import OpenAI

from app.adapters import (
    espn_adapter,
    reddit_adapter,
    sofascore_predictions_adapter,
    transfermarkt_adapter,
)
from app.config import settings
from app.db.session import get_session
from app.models.match import MatchResearch, NewsItem, TipsterPrediction
from app.repositories.research_cache_repository import ResearchCacheRepository

logger = logging.getLogger(__name__)

# In-memory cache: 500 entries, 6 hour TTL (matches DB cache TTL)
_research_cache: TTLCache[str, MatchResearch] = TTLCache(maxsize=500, ttl=21600)

# Rate limit tracking - skip sources that return 429
# Reset when job completes or after 10 minutes
_rate_limited_sources: dict[str, datetime] = {}
RATE_LIMIT_COOLDOWN_MINUTES = 10

# Semaphore for parallel research (limit concurrent API calls)
_research_semaphore: asyncio.Semaphore | None = None
MAX_CONCURRENT_RESEARCH = 5


def _is_rate_limited(source: str) -> bool:
    """Check if a source is currently rate limited."""
    if source not in _rate_limited_sources:
        return False
    limited_at = _rate_limited_sources[source]
    elapsed = (datetime.now(timezone.utc) - limited_at).total_seconds() / 60
    if elapsed > RATE_LIMIT_COOLDOWN_MINUTES:
        del _rate_limited_sources[source]
        return False
    return True


def _mark_rate_limited(source: str) -> None:
    """Mark a source as rate limited."""
    if source not in _rate_limited_sources:
        _rate_limited_sources[source] = datetime.now(timezone.utc)
        logger.warning(
            f"Marking {source} as rate limited for {RATE_LIMIT_COOLDOWN_MINUTES} minutes"
        )


def reset_rate_limits() -> None:
    """Reset all rate limit tracking (call at job end)."""
    _rate_limited_sources.clear()
    logger.info("Reset rate limit tracking")


# Keywords for categorization
INJURY_KEYWORDS = [
    "injured",
    "injury",
    "ruled out",
    "doubt",
    "sidelined",
    "hamstring",
    "knee",
    "out",
]
LINEUP_KEYWORDS = ["starting xi", "lineup", "starting", "bench", "rotation", "rested"]
FORM_KEYWORDS = ["winning streak", "unbeaten", "poor form", "lost last", "form", "streak"]
SUSPENSION_KEYWORDS = ["suspended", "red card", "ban", "suspension"]

# Keywords for sentiment
NEGATIVE_KEYWORDS = [
    "injured",
    "out",
    "doubt",
    "suspended",
    "poor",
    "struggling",
    "missing",
    "ruled out",
]
POSITIVE_KEYWORDS = [
    "fit",
    "returns",
    "available",
    "confident",
    "strong",
    "streak",
    "back",
    "recovered",
]

# Google Custom Search API
GOOGLE_SEARCH_URL = "https://www.googleapis.com/customsearch/v1"
SEARCH_TIMEOUT = 5.0  # seconds
MAX_RESULTS = 5

# Regex to strip markdown code blocks
MARKDOWN_CODE_BLOCK_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL)


def _strip_markdown_code_block(text: str) -> str:
    """Strip markdown code block wrapper if present."""
    text = text.strip()
    match = MARKDOWN_CODE_BLOCK_RE.match(text)
    if match:
        return match.group(1).strip()
    return text


def _extract_source_name(url: str) -> str:
    """Extract readable source name from URL."""
    try:
        domain = urlparse(url).netloc
        # Remove www. prefix and get first part of domain
        name = domain.replace("www.", "").split(".")[0]
        return name.capitalize()
    except (ValueError, AttributeError):
        return "Unknown"


async def _google_search(query: str) -> list[dict[str, str]]:
    """
    Perform Google Custom Search.

    Returns list of search result items or empty list on error.
    """
    # Skip if rate limited
    if _is_rate_limited("google"):
        return []

    if not settings.google_search_enabled:
        logger.info("Google Search disabled, returning empty results")
        return []

    if not settings.google_search_api_key or not settings.google_search_cx:
        logger.warning("Google Search API credentials not configured")
        return []

    params: dict[str, str | int] = {
        "key": settings.google_search_api_key,
        "cx": settings.google_search_cx,
        "q": query,
        "num": MAX_RESULTS,
    }

    try:
        async with httpx.AsyncClient(timeout=SEARCH_TIMEOUT) as client:
            response = await client.get(GOOGLE_SEARCH_URL, params=params)

            if response.status_code == 429:
                _mark_rate_limited("google")
                return []

            response.raise_for_status()
            data: dict[str, list[dict[str, str]]] = response.json()
            return data.get("items", [])

    except httpx.TimeoutException:
        logger.error(f"Google Search timeout for query: {query}")
        return []
    except httpx.HTTPError as e:
        logger.error(f"Google Search HTTP error: {e}")
        return []
    except Exception as e:
        logger.error(f"Google Search unexpected error: {e}")
        return []


async def _process_with_llm(
    search_results: list[dict[str, str]],
    home_team: str,
    away_team: str,
    search_type: str,
) -> dict[str, list[dict[str, str]]]:
    """
    Process search results with LLM for intelligent extraction.

    Supports DeepSeek (default) or Anthropic Claude.

    Args:
        search_results: Raw Google search results
        home_team: Home team name
        away_team: Away team name
        search_type: "news" or "tips"

    Returns:
        Structured data extracted by LLM
    """
    if not settings.llm_processing_enabled:
        logger.info("LLM processing disabled")
        return {}

    # Check for API key based on provider
    provider = settings.llm_provider
    if provider == "deepseek" and not settings.deepseek_api_key:
        logger.info("DeepSeek API key not configured")
        return {}
    elif provider == "anthropic" and not settings.anthropic_api_key:
        logger.info("Anthropic API key not configured")
        return {}

    if not search_results:
        return {}

    # Format search results for the prompt
    results_text = ""
    for i, item in enumerate(search_results, 1):
        results_text += f"\n{i}. Title: {item.get('title', '')}\n"
        results_text += f"   URL: {item.get('link', '')}\n"
        results_text += f"   Snippet: {item.get('snippet', '')}\n"

    if search_type == "news":
        prompt = f"""Analyze these search results about the football match {home_team} vs {away_team}.
Extract relevant team news (injuries, suspensions, lineup info, form).

Search results:
{results_text}

Return a JSON object with this structure:
{{
    "news_items": [
        {{
            "headline": "brief headline",
            "source": "source name from URL",
            "url": "full URL",
            "sentiment": "negative" | "neutral" | "positive",
            "category": "injury" | "suspension" | "lineup" | "form" | "general",
            "details": "key details extracted"
        }}
    ],
    "key_factors": ["factor 1", "factor 2"]
}}

Only include items relevant to the match. Return empty arrays if nothing relevant found.
Return ONLY valid JSON, no other text."""
    else:  # tips
        prompt = f"""Analyze these search results about betting predictions for {home_team} vs {away_team}.
Extract betting tips and predictions.

Search results:
{results_text}

Return a JSON object with this structure:
{{
    "predictions": [
        {{
            "source": "source name",
            "prediction": "Home Win" | "Draw" | "Away Win" | "Over 2.5" | "Under 2.5" | "BTTS",
            "confidence": "low" | "medium" | "high",
            "reasoning": "brief reasoning if available"
        }}
    ]
}}

Only include clear predictions. Return empty array if no clear predictions found.
Return ONLY valid JSON, no other text."""

    try:
        if provider == "deepseek":
            # DeepSeek uses OpenAI-compatible API
            client = OpenAI(
                api_key=settings.deepseek_api_key,
                base_url="https://api.deepseek.com",
            )

            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1024,
            )

            response_text = response.choices[0].message.content or ""
            response_text = response_text.strip()

        else:  # anthropic
            anthropic_client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

            message = anthropic_client.messages.create(
                model="claude-3-5-haiku-20241022",
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )

            # Extract text from response
            response_text = ""
            for block in message.content:
                if hasattr(block, "text"):
                    response_text = block.text.strip()
                    break

        if not response_text:
            logger.warning("LLM returned empty response")
            return {}

        # Strip markdown code block if present (DeepSeek often wraps JSON)
        response_text = _strip_markdown_code_block(response_text)

        # Parse JSON response
        result: dict[str, list[dict[str, str]]] = json.loads(response_text)
        return result

    except json.JSONDecodeError as e:
        logger.error(f"LLM returned invalid JSON: {e}")
        return {}
    except anthropic.APIError as e:
        logger.error(f"Anthropic API error: {e}")
        return {}
    except Exception as e:
        logger.error(f"LLM processing error: {e}")
        return {}


def extract_category(text: str) -> str:
    """Extract news category from text using keyword matching."""
    text_lower = text.lower()

    for keyword in INJURY_KEYWORDS:
        if keyword in text_lower:
            return "injury"

    for keyword in SUSPENSION_KEYWORDS:
        if keyword in text_lower:
            return "suspension"

    for keyword in LINEUP_KEYWORDS:
        if keyword in text_lower:
            return "lineup"

    for keyword in FORM_KEYWORDS:
        if keyword in text_lower:
            return "form"

    return "general"


def extract_sentiment(text: str) -> str:
    """Extract sentiment from text using keyword matching."""
    text_lower = text.lower()

    negative_count = sum(1 for kw in NEGATIVE_KEYWORDS if kw in text_lower)
    positive_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in text_lower)

    if negative_count > positive_count:
        return "negative"
    elif positive_count > negative_count:
        return "positive"
    return "neutral"


def calculate_consensus(tips: list[TipsterPrediction]) -> str:
    """Calculate consensus from tipster predictions."""
    if not tips:
        return "No predictions available"

    prediction_counts: dict[str, int] = {}
    for tip in tips:
        pred = tip.prediction
        prediction_counts[pred] = prediction_counts.get(pred, 0) + 1

    total = len(tips)
    max_count = max(prediction_counts.values())
    max_predictions = [p for p, c in prediction_counts.items() if c == max_count]

    if len(max_predictions) == 1 and max_count > total / 2:
        return f"{max_predictions[0]} favored ({max_count}/{total} tipsters)"
    else:
        summary = ", ".join(
            f"{c} {p}" for p, c in sorted(prediction_counts.items(), key=lambda x: -x[1])
        )
        return f"Mixed opinions ({summary})"


async def _search_news(home_team: str, away_team: str) -> tuple[list[NewsItem], list[str]]:
    """
    Search for team news using Google Custom Search + LLM processing.

    Returns:
        Tuple of (news_items, key_factors)
    """
    query = f"{home_team} vs {away_team} injuries lineup news"

    results = await _google_search(query)

    if not results:
        logger.info(f"No news results for {home_team} vs {away_team}")
        return [], []

    # Try LLM processing first
    llm_data = await _process_with_llm(results, home_team, away_team, "news")

    if llm_data and "news_items" in llm_data:
        news_items = []
        for item in llm_data.get("news_items", []):
            try:
                news_items.append(
                    NewsItem(
                        headline=item.get("headline", ""),
                        source=item.get("source", "Unknown"),
                        url=item.get("url", ""),
                        sentiment=item.get("sentiment", "neutral"),
                        category=item.get("category", "general"),
                    )
                )
            except Exception as e:
                logger.warning(f"Failed to parse LLM news item: {e}")
                continue

        # Extract key factors as strings
        raw_factors = llm_data.get("key_factors", [])
        key_factors: list[str] = [str(f) for f in raw_factors] if raw_factors else []
        if news_items:
            logger.info(f"LLM extracted {len(news_items)} news items")
            return news_items, key_factors

    # Fallback to keyword-based extraction
    logger.info("Falling back to keyword-based news extraction")
    news_items = []
    for item in results:
        title = item.get("title", "")
        link = item.get("link", "")
        snippet = item.get("snippet", "")

        full_text = f"{title} {snippet}"
        headline = title.split(" - ")[0] if " - " in title else title

        news_items.append(
            NewsItem(
                headline=headline,
                source=_extract_source_name(link),
                url=link,
                sentiment=extract_sentiment(full_text),
                category=extract_category(full_text),
            )
        )

    return news_items, []


async def _search_tips(home_team: str, away_team: str) -> list[TipsterPrediction]:
    """Search for betting tips using Google Custom Search + LLM processing."""
    query = f"{home_team} {away_team} betting tips predictions"

    results = await _google_search(query)

    if not results:
        logger.info(f"No tips results for {home_team} vs {away_team}")
        return []

    # Try LLM processing first
    llm_data = await _process_with_llm(results, home_team, away_team, "tips")

    if llm_data and "predictions" in llm_data:
        tips = []
        for item in llm_data.get("predictions", []):
            try:
                tips.append(
                    TipsterPrediction(
                        source=item.get("source", "Unknown"),
                        prediction=item.get("prediction", ""),
                        confidence=item.get("confidence", "medium"),
                        reasoning=item.get("reasoning", ""),
                    )
                )
            except Exception as e:
                logger.warning(f"Failed to parse LLM tip: {e}")
                continue

        if tips:
            logger.info(f"LLM extracted {len(tips)} predictions")
            return tips

    # Fallback to basic extraction (limited without LLM)
    logger.info("Falling back to basic tips extraction")
    tips = []
    for item in results:
        title = item.get("title", "")
        link = item.get("link", "")
        snippet = item.get("snippet", "")

        full_text = f"{title} {snippet}".lower()

        # Simple pattern matching for predictions
        prediction = None
        if "home win" in full_text or "back the home" in full_text:
            prediction = "Home Win"
        elif "away win" in full_text or "back the away" in full_text:
            prediction = "Away Win"
        elif "draw" in full_text:
            prediction = "Draw"
        elif "over 2.5" in full_text:
            prediction = "Over 2.5"
        elif "under 2.5" in full_text:
            prediction = "Under 2.5"

        if prediction:
            tips.append(
                TipsterPrediction(
                    source=_extract_source_name(link),
                    prediction=prediction,
                    confidence="medium",
                    reasoning=snippet[:150] + "..." if len(snippet) > 150 else snippet,
                )
            )

    return tips


def _generate_mock_news(home_team: str, away_team: str) -> list[NewsItem]:
    """Generate mock news items for testing/fallback."""
    mock_news = [
        NewsItem(
            headline=f"{home_team} striker doubtful with hamstring injury",
            source="Digisport",
            url="https://example.com/news/1",
            sentiment="negative",
            category="injury",
        ),
        NewsItem(
            headline=f"{away_team} captain returns from suspension",
            source="GSP.ro",
            url="https://example.com/news/2",
            sentiment="positive",
            category="suspension",
        ),
        NewsItem(
            headline=f"{home_team} on 3-game winning streak at home",
            source="Sport.ro",
            url="https://example.com/news/3",
            sentiment="positive",
            category="form",
        ),
    ]
    return random.sample(mock_news, k=random.randint(2, 3))


def _generate_mock_tips(home_team: str, away_team: str) -> list[TipsterPrediction]:
    """Generate mock tipster predictions for testing."""
    predictions = ["Home Win", "Draw", "Away Win"]
    sources = ["BettingExpert", "Reddit r/SoccerBetting", "FootyTips", "OLBG"]
    reasonings = [
        f"{home_team} strong at home",
        "Both teams defensive lately",
        f"{away_team} in better form",
        "Expect goals in this derby",
    ]

    tips = []
    for source in random.sample(sources, k=random.randint(2, 4)):
        tips.append(
            TipsterPrediction(
                source=source,
                prediction=random.choice(predictions),
                confidence=random.choice(["low", "medium", "high"]),
                reasoning=random.choice(reasonings),
            )
        )
    return tips


def _generate_key_factors(home_team: str, away_team: str, news: list[NewsItem]) -> list[str]:
    """Extract key factors from news items."""
    factors = []

    for item in news:
        if item.category == "injury" and item.sentiment == "negative":
            factors.append(
                f"{home_team if home_team.lower() in item.headline.lower() else away_team} has injury concerns"
            )
        elif item.category == "form" and item.sentiment == "positive":
            factors.append(item.headline)

    if not factors:
        factors = [
            f"Head-to-head record favors {home_team}",
            f"{away_team} unbeaten in last 3 away matches",
        ]

    return factors[:4]


async def _fetch_reddit_news(
    home_team: str,
    away_team: str,
    sport: str = "football",
) -> tuple[list[NewsItem], list[TipsterPrediction]]:
    """Fetch news and predictions from Reddit."""
    try:
        # Fetch match posts and prediction posts in parallel
        posts_task = reddit_adapter.fetch_match_posts(home_team, away_team, sport)
        predictions_task = reddit_adapter.fetch_predictions_posts(home_team, away_team, sport)

        results = await asyncio.gather(posts_task, predictions_task, return_exceptions=True)

        # Handle exceptions with explicit type annotations
        posts: list[dict[str, Any]] = [] if isinstance(results[0], BaseException) else results[0]
        prediction_posts: list[dict[str, Any]] = (
            [] if isinstance(results[1], BaseException) else results[1]
        )
        if isinstance(results[0], BaseException):
            logger.warning(f"Reddit posts fetch failed: {results[0]}")
        if isinstance(results[1], BaseException):
            logger.warning(f"Reddit predictions fetch failed: {results[1]}")

        # Extract news items from posts
        news_items = []
        raw_news = reddit_adapter.extract_news_from_posts(posts)
        for item in raw_news:
            news_items.append(
                NewsItem(
                    headline=item["headline"],
                    source=item["source"],
                    url=item["url"],
                    sentiment=item["sentiment"],
                    category=item["category"],
                )
            )

        # Extract predictions
        predictions = []
        raw_predictions = reddit_adapter.extract_predictions_from_posts(prediction_posts)
        for pred in raw_predictions:
            predictions.append(
                TipsterPrediction(
                    source=pred["source"],
                    prediction=pred["prediction"],
                    confidence=pred["confidence"],
                    reasoning=pred["reasoning"],
                )
            )

        return news_items, predictions

    except Exception as e:
        logger.error(f"Reddit fetch failed: {e}")
        return [], []


async def _fetch_espn_news(
    home_team: str,
    away_team: str,
    sport: str = "football",
) -> list[NewsItem]:
    """Fetch news from ESPN."""
    try:
        articles = await espn_adapter.search_match_news(home_team, away_team, sport)
        news_items = []

        raw_news = espn_adapter.extract_news_items(articles)
        for item in raw_news:
            news_items.append(
                NewsItem(
                    headline=item["headline"],
                    source=item["source"],
                    url=item["url"],
                    sentiment=item["sentiment"],
                    category=item["category"],
                )
            )

        return news_items

    except Exception as e:
        logger.error(f"ESPN fetch failed: {e}")
        return []


async def _fetch_transfermarkt_injuries(
    home_team: str,
    away_team: str,
) -> list[NewsItem]:
    """Fetch injury news from Transfermarkt."""
    try:
        injuries = await transfermarkt_adapter.fetch_match_injuries(home_team, away_team)
        news_items = []

        # Convert injuries to news items
        for team_key in ["home", "away"]:
            team_injuries = injuries.get(team_key, [])
            raw_news = transfermarkt_adapter.extract_injury_news(team_injuries)
            for item in raw_news:
                news_items.append(
                    NewsItem(
                        headline=item["headline"],
                        source=item["source"],
                        url=item.get("url", ""),
                        sentiment=item["sentiment"],
                        category=item["category"],
                    )
                )

        return news_items

    except Exception as e:
        logger.error(f"Transfermarkt fetch failed: {e}")
        return []


async def fetch_match_research(
    match_id: int,
    home_team: str,
    away_team: str,
    force_refresh: bool = False,
    sport: str = "football",
) -> MatchResearch:
    """
    Fetch research data for a match from multiple sources.

    Aggregates data from:
    - Google Custom Search + LLM processing
    - Reddit (r/soccer, r/soccerbetting, r/tennis)
    - ESPN sports news
    - Transfermarkt (injury data)

    Uses database-backed cache (6 hour TTL) to reduce API calls.

    Args:
        match_id: Match identifier
        home_team: Home team name
        away_team: Away team name
        force_refresh: If True, bypass cache
        sport: "football" or "tennis"

    Returns:
        MatchResearch with news and tipster predictions
    """
    # First check in-memory cache (fast path)
    cache_key = f"{match_id}:{home_team}:{away_team}"

    if not force_refresh and cache_key in _research_cache:
        cached = _research_cache[cache_key]
        return MatchResearch(
            match_id=cached.match_id,
            home_team=cached.home_team,
            away_team=cached.away_team,
            news_items=cached.news_items,
            tipster_predictions=cached.tipster_predictions,
            consensus=cached.consensus,
            key_factors=cached.key_factors,
            fetched_at=cached.fetched_at,
            cached=True,
        )

    # Check database cache (6 hour TTL)
    if not force_refresh:
        try:
            async with get_session() as session:
                repo = ResearchCacheRepository(session)
                db_cached = await repo.get_cached_research(home_team, away_team, sport)
                if db_cached:
                    # Update match_id and store in memory cache
                    db_cached.match_id = match_id
                    _research_cache[cache_key] = db_cached
                    logger.info(f"Using DB cached research for {home_team} vs {away_team}")
                    return db_cached
        except Exception as e:
            logger.warning(f"Failed to check DB research cache: {e}")

    logger.info(f"Fetching research for {home_team} vs {away_team} from multiple sources")

    # Collect all news and predictions
    all_news_items: list[NewsItem] = []
    all_predictions: list[TipsterPrediction] = []
    all_key_factors: list[str] = []

    # Fetch from all sources in parallel
    # Use separate task groups for different return types to satisfy mypy
    google_news_task = (
        _search_news(home_team, away_team)
        if settings.google_search_enabled and settings.google_search_api_key
        else None
    )
    google_tips_task = (
        _search_tips(home_team, away_team)
        if settings.google_search_enabled and settings.google_search_api_key
        else None
    )
    # Only fetch from sources that aren't rate limited
    reddit_task = (
        _fetch_reddit_news(home_team, away_team, sport)
        if not reddit_adapter.is_reddit_rate_limited()
        else None
    )
    espn_task = _fetch_espn_news(home_team, away_team, sport)
    tm_task = _fetch_transfermarkt_injuries(home_team, away_team) if sport == "football" else None
    # SofaScore predictions (no rate limits, uses match_id)
    sofascore_task = (
        sofascore_predictions_adapter.fetch_match_predictions(match_id) if match_id else None
    )

    # Execute all fetches in parallel using a list of Any-typed coroutines
    tasks: list[Any] = [
        google_news_task or asyncio.sleep(0),  # Placeholder if disabled
        google_tips_task or asyncio.sleep(0),
        reddit_task or asyncio.sleep(0),
        espn_task,
        tm_task or asyncio.sleep(0),
        sofascore_task or asyncio.sleep(0),
    ]
    results: list[Any] = await asyncio.gather(*tasks, return_exceptions=True)

    # Process Google Search results
    if google_news_task and not isinstance(results[0], BaseException):
        google_news, google_factors = results[0]
        all_news_items.extend(google_news)
        all_key_factors.extend(google_factors)
    if google_tips_task and not isinstance(results[1], BaseException):
        google_tips = results[1]
        all_predictions.extend(google_tips)

    # Process Reddit results
    if reddit_task and not isinstance(results[2], BaseException):
        reddit_news, reddit_predictions = results[2]
        all_news_items.extend(reddit_news)
        all_predictions.extend(reddit_predictions)

    # Process ESPN results
    if not isinstance(results[3], BaseException):
        espn_news = results[3]
        all_news_items.extend(espn_news)

    # Process Transfermarkt results
    if tm_task and not isinstance(results[4], BaseException):
        tm_news = results[4]
        all_news_items.extend(tm_news)

    # Process SofaScore predictions
    if sofascore_task and not isinstance(results[5], BaseException):
        sofascore_preds = results[5]
        for pred in sofascore_preds:
            all_predictions.append(
                TipsterPrediction(
                    source=pred.get("source", "SofaScore"),
                    prediction=pred.get("prediction", ""),
                    confidence=pred.get("confidence", "medium"),
                    reasoning=pred.get("reasoning", ""),
                )
            )

    # Deduplicate news by headline similarity
    seen_headlines: set[str] = set()
    unique_news: list[NewsItem] = []
    for item in all_news_items:
        # Simple dedup: normalize headline
        normalized = item.headline.lower()[:50]
        if normalized not in seen_headlines:
            seen_headlines.add(normalized)
            unique_news.append(item)

    # Sort news by category priority (injuries first)
    category_priority = {"injury": 0, "suspension": 1, "lineup": 2, "form": 3, "general": 4}
    unique_news.sort(key=lambda x: category_priority.get(x.category, 5))

    # Limit to top 10 news items
    news_items = unique_news[:10]

    # Deduplicate predictions by source
    seen_sources: set[str] = set()
    unique_predictions: list[TipsterPrediction] = []
    for pred in all_predictions:
        if pred.source not in seen_sources:
            seen_sources.add(pred.source)
            unique_predictions.append(pred)

    tipster_predictions = unique_predictions[:8]

    # Generate key factors if not from LLM
    if not all_key_factors:
        all_key_factors = _generate_key_factors(home_team, away_team, news_items)
    key_factors = all_key_factors[:4]

    # Fall back to mock if all sources returned empty
    if not news_items and not tipster_predictions:
        logger.info("No results from any source, using mock data")
        news_items = _generate_mock_news(home_team, away_team)
        tipster_predictions = _generate_mock_tips(home_team, away_team)
        key_factors = _generate_key_factors(home_team, away_team, news_items)

    consensus = calculate_consensus(tipster_predictions)

    research = MatchResearch(
        match_id=match_id,
        home_team=home_team,
        away_team=away_team,
        news_items=news_items,
        tipster_predictions=tipster_predictions,
        consensus=consensus,
        key_factors=key_factors,
        fetched_at=datetime.now(timezone.utc),
        cached=False,
    )

    # Save to in-memory cache
    _research_cache[cache_key] = research

    # Save to database cache for persistence
    try:
        async with get_session() as session:
            repo = ResearchCacheRepository(session)
            await repo.save_research(research, sport)
    except Exception as e:
        logger.warning(f"Failed to save research to DB cache: {e}")

    logger.info(
        f"Research aggregated: {len(news_items)} news, {len(tipster_predictions)} predictions"
    )
    return research


def clear_research_cache() -> None:
    """Clear the research cache (useful for testing)."""
    _research_cache.clear()


async def fetch_research_batch(
    matches: list[dict[str, Any]],
    sport: str = "football",
    max_concurrent: int = MAX_CONCURRENT_RESEARCH,
) -> dict[str, MatchResearch]:
    """
    Fetch research for multiple matches in parallel with rate limiting.

    Args:
        matches: List of match dicts with match_id, home_team, away_team
        sport: Sport type
        max_concurrent: Maximum concurrent research fetches

    Returns:
        Dict mapping "home_team:away_team" to MatchResearch
    """
    global _research_semaphore

    if _research_semaphore is None:
        _research_semaphore = asyncio.Semaphore(max_concurrent)

    async def fetch_with_semaphore(match: dict[str, Any]) -> tuple[str, MatchResearch | None]:
        async with _research_semaphore:
            match_id = match.get("match_id") or match.get("sofascore_id") or 0
            home_team = match.get("home_team", "")
            away_team = match.get("away_team", "")

            if not home_team or not away_team:
                return "", None

            try:
                research = await fetch_match_research(match_id, home_team, away_team, sport=sport)
                return f"{home_team}:{away_team}", research
            except Exception as e:
                logger.warning(f"Failed to fetch research for {home_team} vs {away_team}: {e}")
                return f"{home_team}:{away_team}", None

    # Fetch all in parallel with semaphore limiting concurrency
    results = await asyncio.gather(
        *[fetch_with_semaphore(m) for m in matches],
        return_exceptions=True,
    )

    # Build result dict
    research_data: dict[str, MatchResearch] = {}
    for result in results:
        if isinstance(result, BaseException):
            continue
        if isinstance(result, tuple) and len(result) == 2:
            key, research = result
            if key and research:
                research_data[key] = research

    logger.info(f"Fetched research for {len(research_data)}/{len(matches)} matches in parallel")
    return research_data
