# Google Custom Search API Integration Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace mock data in news_sentiment_adapter.py with real Google Custom Search API calls.

**Architecture:** Keep existing caching, keyword extraction, and consensus logic. Replace mock generators with real HTTP calls to Google API.

---

## Task 1: Add Dependencies and Config

**Files:**
- Modify: `backend/app/config.py`
- Modify: `backend/pyproject.toml`
- Modify: `backend/.env.example`

**Step 1: Add httpx dependency**

```bash
cd backend && source venv/bin/activate
pip install httpx
```

**Step 2: Add to pyproject.toml dependencies**

Add `httpx` to the dependencies list.

**Step 3: Add config settings**

Add to `backend/app/config.py` in the Settings class:

```python
# Google Custom Search API
google_search_api_key: str = ""
google_search_cx: str = ""
google_search_enabled: bool = True
```

**Step 4: Update .env.example**

Add:

```
# Google Custom Search API
GOOGLE_SEARCH_API_KEY=your_api_key_here
GOOGLE_SEARCH_CX=your_search_engine_id_here
```

**Step 5: Verify config loads**

```bash
python -c "from app.config import settings; print(settings.google_search_api_key[:10] if settings.google_search_api_key else 'not set')"
```

**Step 6: Commit**

```bash
git add backend/app/config.py backend/pyproject.toml backend/.env.example
git commit -m "feat: add Google Custom Search API configuration"
```

---

## Task 2: Implement Google Search Client

**Files:**
- Modify: `backend/app/adapters/news_sentiment_adapter.py`

**Step 1: Add imports**

Add at top of file:

```python
import httpx
from app.config import settings
```

**Step 2: Add constants**

Add after existing constants:

```python
GOOGLE_SEARCH_URL = "https://www.googleapis.com/customsearch/v1"
SEARCH_TIMEOUT = 5.0  # seconds
MAX_RESULTS = 5
```

**Step 3: Add domain extraction helper**

```python
def _extract_source_name(url: str) -> str:
    """Extract readable source name from URL."""
    try:
        from urllib.parse import urlparse
        domain = urlparse(url).netloc
        # Remove www. prefix and .com/.ro/etc suffix
        name = domain.replace("www.", "").split(".")[0]
        return name.capitalize()
    except Exception:
        return "Unknown"
```

**Step 4: Add search function**

```python
async def _google_search(query: str) -> list[dict]:
    """
    Perform Google Custom Search.

    Returns list of search result items or empty list on error.
    """
    if not settings.google_search_enabled:
        logger.info("Google Search disabled, returning empty results")
        return []

    if not settings.google_search_api_key or not settings.google_search_cx:
        logger.warning("Google Search API credentials not configured")
        return []

    params = {
        "key": settings.google_search_api_key,
        "cx": settings.google_search_cx,
        "q": query,
        "num": MAX_RESULTS,
    }

    try:
        async with httpx.AsyncClient(timeout=SEARCH_TIMEOUT) as client:
            response = await client.get(GOOGLE_SEARCH_URL, params=params)

            if response.status_code == 429:
                logger.error("Google Search rate limit exceeded")
                return []

            response.raise_for_status()
            data = response.json()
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
```

**Step 5: Commit**

```bash
git add backend/app/adapters/news_sentiment_adapter.py
git commit -m "feat: add Google Custom Search client function"
```

---

## Task 3: Replace Mock News with Real Search

**Files:**
- Modify: `backend/app/adapters/news_sentiment_adapter.py`

**Step 1: Add real news search function**

```python
async def _search_news(home_team: str, away_team: str) -> list[NewsItem]:
    """Search for team news using Google Custom Search."""
    query = f"{home_team} vs {away_team} injuries lineup news"

    results = await _google_search(query)

    if not results:
        logger.info(f"No news results for {home_team} vs {away_team}")
        return []

    news_items = []
    for item in results:
        title = item.get("title", "")
        link = item.get("link", "")
        snippet = item.get("snippet", "")

        # Combine title and snippet for better categorization
        full_text = f"{title} {snippet}"

        news_items.append(NewsItem(
            headline=title.split(" - ")[0] if " - " in title else title,  # Remove source suffix
            source=_extract_source_name(link),
            url=link,
            sentiment=extract_sentiment(full_text),
            category=extract_category(full_text),
        ))

    return news_items
```

**Step 2: Keep mock function for fallback/testing**

Rename existing function:

```python
def _generate_mock_news(home_team: str, away_team: str) -> list[NewsItem]:
    """Generate mock news items for testing/fallback."""
    # ... existing code unchanged ...
```

**Step 3: Commit**

```bash
git add backend/app/adapters/news_sentiment_adapter.py
git commit -m "feat: add real news search function"
```

---

## Task 4: Replace Mock Tips with Real Search

**Files:**
- Modify: `backend/app/adapters/news_sentiment_adapter.py`

**Step 1: Add prediction extraction helper**

```python
PREDICTION_PATTERNS = [
    ("home win", "Home Win"),
    ("home victory", "Home Win"),
    ("1x2: 1", "Home Win"),
    ("draw", "Draw"),
    ("1x2: x", "Draw"),
    ("away win", "Away Win"),
    ("away victory", "Away Win"),
    ("1x2: 2", "Away Win"),
    ("over 2.5", "Over 2.5"),
    ("under 2.5", "Under 2.5"),
    ("btts", "Both Teams to Score"),
]

def _extract_prediction(text: str) -> str:
    """Extract betting prediction from text."""
    text_lower = text.lower()
    for pattern, prediction in PREDICTION_PATTERNS:
        if pattern in text_lower:
            return prediction
    return "No clear prediction"
```

**Step 2: Add real tips search function**

```python
async def _search_tips(home_team: str, away_team: str) -> list[TipsterPrediction]:
    """Search for betting tips using Google Custom Search."""
    query = f"{home_team} {away_team} betting tips predictions"

    results = await _google_search(query)

    if not results:
        logger.info(f"No tips results for {home_team} vs {away_team}")
        return []

    tips = []
    for item in results:
        title = item.get("title", "")
        link = item.get("link", "")
        snippet = item.get("snippet", "")

        full_text = f"{title} {snippet}"
        prediction = _extract_prediction(full_text)

        # Skip if no clear prediction found
        if prediction == "No clear prediction":
            continue

        tips.append(TipsterPrediction(
            source=_extract_source_name(link),
            prediction=prediction,
            confidence="medium",  # Google doesn't provide confidence
            reasoning=snippet[:150] + "..." if len(snippet) > 150 else snippet,
        ))

    return tips
```

**Step 3: Keep mock function for fallback/testing**

Rename existing function:

```python
def _generate_mock_tips(home_team: str, away_team: str) -> list[TipsterPrediction]:
    """Generate mock tipster predictions for testing/fallback."""
    # ... existing code unchanged ...
```

**Step 4: Commit**

```bash
git add backend/app/adapters/news_sentiment_adapter.py
git commit -m "feat: add real tips search function"
```

---

## Task 5: Update fetch_match_research to Use Real Search

**Files:**
- Modify: `backend/app/adapters/news_sentiment_adapter.py`

**Step 1: Update the main function**

Replace the mock calls in `fetch_match_research()`:

```python
async def fetch_match_research(
    match_id: int,
    home_team: str,
    away_team: str,
    force_refresh: bool = False,
) -> MatchResearch:
    """
    Fetch research data for a match.

    Uses Google Custom Search for real data, falls back to mock if disabled/failed.
    """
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

    logger.info(f"Fetching research for {home_team} vs {away_team}")

    # Use real search if enabled, otherwise fall back to mock
    if settings.google_search_enabled and settings.google_search_api_key:
        news_items = await _search_news(home_team, away_team)
        tipster_predictions = await _search_tips(home_team, away_team)

        # Fall back to mock if both searches returned empty
        if not news_items and not tipster_predictions:
            logger.info("No search results, using mock data")
            news_items = _generate_mock_news(home_team, away_team)
            tipster_predictions = _generate_mock_tips(home_team, away_team)
    else:
        news_items = _generate_mock_news(home_team, away_team)
        tipster_predictions = _generate_mock_tips(home_team, away_team)

    consensus = calculate_consensus(tipster_predictions)
    key_factors = _generate_key_factors(home_team, away_team, news_items)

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

    _research_cache[cache_key] = research
    return research
```

**Step 2: Commit**

```bash
git add backend/app/adapters/news_sentiment_adapter.py
git commit -m "feat: integrate real Google Search in fetch_match_research"
```

---

## Task 6: Add Tests for Google Search Integration

**Files:**
- Modify: `backend/tests/adapters/test_news_sentiment_adapter.py`

**Step 1: Install test dependency**

```bash
pip install respx
```

**Step 2: Add to pyproject.toml dev dependencies**

Add `respx` to dev dependencies.

**Step 3: Add integration tests**

Add new test class:

```python
import respx
from httpx import Response

class TestGoogleSearchIntegration:
    @pytest.mark.asyncio
    @respx.mock
    async def test_search_news_success(self):
        """Test successful news search."""
        mock_response = {
            "items": [
                {
                    "title": "FCSB striker injured - Digisport",
                    "link": "https://digisport.ro/news/1",
                    "snippet": "The striker is ruled out with a hamstring injury"
                }
            ]
        }

        respx.get("https://www.googleapis.com/customsearch/v1").mock(
            return_value=Response(200, json=mock_response)
        )

        from app.adapters.news_sentiment_adapter import _search_news
        results = await _search_news("FCSB", "CFR Cluj")

        assert len(results) == 1
        assert results[0].category == "injury"
        assert results[0].sentiment == "negative"

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_handles_timeout(self):
        """Test graceful handling of timeout."""
        respx.get("https://www.googleapis.com/customsearch/v1").mock(
            side_effect=httpx.TimeoutException("timeout")
        )

        from app.adapters.news_sentiment_adapter import _search_news
        results = await _search_news("FCSB", "CFR Cluj")

        assert results == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_handles_rate_limit(self):
        """Test graceful handling of rate limit."""
        respx.get("https://www.googleapis.com/customsearch/v1").mock(
            return_value=Response(429, json={"error": "rate limited"})
        )

        from app.adapters.news_sentiment_adapter import _search_news
        results = await _search_news("FCSB", "CFR Cluj")

        assert results == []
```

**Step 4: Run tests**

```bash
pytest tests/adapters/test_news_sentiment_adapter.py -v
```

**Step 5: Commit**

```bash
git add backend/tests/adapters/test_news_sentiment_adapter.py backend/pyproject.toml
git commit -m "test: add Google Search integration tests"
```

---

## Task 7: Manual Verification

**Step 1: Run all tests**

```bash
pytest --cov=app -v
```

**Step 2: Run linting**

```bash
black app/ tests/
ruff check app/ tests/ --fix
mypy app/
```

**Step 3: Start backend and test manually**

```bash
uvicorn app.main:app --reload
```

In another terminal:

```bash
curl http://localhost:8000/api/matches/1/research | jq
```

Verify:
- Real news headlines appear (not mock data)
- Sources are extracted correctly
- Sentiment/category detection works
- Results are cached on second call

**Step 4: Final commit**

```bash
git add -A
git commit -m "chore: final cleanup for Google Search integration"
git push origin main
```

---

## Summary

| Task | Description |
|------|-------------|
| 1 | Add httpx dependency and config settings |
| 2 | Implement Google Search client function |
| 3 | Replace mock news with real search |
| 4 | Replace mock tips with real search |
| 5 | Update fetch_match_research to use real search |
| 6 | Add integration tests |
| 7 | Manual verification |

**Total commits:** 7
