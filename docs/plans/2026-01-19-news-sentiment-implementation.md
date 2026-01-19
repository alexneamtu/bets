# News & Sentiment Research Feature Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add pre-match research page showing news (injuries, lineups) and betting tipster predictions.

**Architecture:** New `/api/matches/{id}/research` endpoint returns structured news and tips data. Frontend navigates to `/match/{id}` research page on match click. Initial version uses mock data with interface ready for real search API integration.

**Tech Stack:** FastAPI, Pydantic, React, TypeScript, React Router

---

## Task 1: Backend Research Models

**Files:**
- Modify: `backend/app/models/match.py`
- Test: `backend/tests/test_research_models.py`

**Step 1: Write the failing test**

Create `backend/tests/test_research_models.py`:

```python
"""Tests for research data models."""

import pytest
from datetime import datetime, timezone

from app.models.match import NewsItem, TipsterPrediction, MatchResearch


class TestNewsItem:
    def test_create_news_item(self):
        item = NewsItem(
            headline="FCSB striker ruled out",
            source="Digisport",
            url="https://example.com/news",
            sentiment="negative",
            category="injury",
        )
        assert item.headline == "FCSB striker ruled out"
        assert item.sentiment == "negative"
        assert item.category == "injury"

    def test_news_item_default_sentiment(self):
        item = NewsItem(
            headline="Match preview",
            source="Sport.ro",
            url="https://example.com",
            category="general",
        )
        assert item.sentiment == "neutral"


class TestTipsterPrediction:
    def test_create_tipster_prediction(self):
        tip = TipsterPrediction(
            source="BettingExpert",
            prediction="Home Win",
            reasoning="Strong home form",
        )
        assert tip.source == "BettingExpert"
        assert tip.prediction == "Home Win"
        assert tip.confidence == "medium"  # default

    def test_tipster_with_confidence(self):
        tip = TipsterPrediction(
            source="Reddit",
            prediction="Draw",
            confidence="high",
            reasoning="Both teams defensive",
        )
        assert tip.confidence == "high"


class TestMatchResearch:
    def test_create_match_research(self):
        research = MatchResearch(
            match_id=1,
            home_team="FCSB",
            away_team="CFR Cluj",
            news_items=[],
            tipster_predictions=[],
            consensus="No consensus",
            key_factors=[],
            fetched_at=datetime.now(timezone.utc),
            cached=False,
        )
        assert research.match_id == 1
        assert research.home_team == "FCSB"
        assert research.cached is False
```

**Step 2: Run test to verify it fails**

```bash
cd backend && source venv/bin/activate
pytest tests/test_research_models.py -v
```

Expected: FAIL with `ImportError: cannot import name 'NewsItem'`

**Step 3: Add models to match.py**

Add to `backend/app/models/match.py` (after existing classes):

```python
class NewsItem(BaseModel):
    """News item about a team or match"""

    headline: str = Field(..., min_length=1, max_length=500)
    source: str = Field(..., min_length=1, max_length=100)
    url: str = Field(..., min_length=1)
    sentiment: str = Field(default="neutral")  # negative, neutral, positive
    category: str = Field(..., min_length=1)  # injury, lineup, form, suspension, general


class TipsterPrediction(BaseModel):
    """Betting tip from a tipster or community"""

    source: str = Field(..., min_length=1, max_length=100)
    prediction: str = Field(..., min_length=1, max_length=100)
    confidence: str = Field(default="medium")  # low, medium, high
    reasoning: str = Field(default="")


class MatchResearch(BaseModel):
    """Research data for a match including news and tips"""

    match_id: int = Field(..., gt=0)
    home_team: str
    away_team: str
    news_items: list[NewsItem] = Field(default_factory=list)
    tipster_predictions: list[TipsterPrediction] = Field(default_factory=list)
    consensus: str = Field(default="No data available")
    key_factors: list[str] = Field(default_factory=list)
    fetched_at: datetime
    cached: bool = False
```

Also add `datetime` to imports at top of file:

```python
from datetime import datetime
```

**Step 4: Run test to verify it passes**

```bash
pytest tests/test_research_models.py -v
```

Expected: PASS (3 tests)

**Step 5: Commit**

```bash
git add backend/app/models/match.py backend/tests/test_research_models.py
git commit -m "feat: add research data models (NewsItem, TipsterPrediction, MatchResearch)"
```

---

## Task 2: Backend News Sentiment Adapter

**Files:**
- Create: `backend/app/adapters/news_sentiment_adapter.py`
- Test: `backend/tests/adapters/test_news_sentiment_adapter.py`

**Step 1: Write the failing test**

Create `backend/tests/adapters/test_news_sentiment_adapter.py`:

```python
"""Tests for news sentiment adapter."""

import pytest
from datetime import datetime, timezone

from app.adapters.news_sentiment_adapter import (
    fetch_match_research,
    extract_category,
    extract_sentiment,
    calculate_consensus,
)
from app.models.match import NewsItem, TipsterPrediction


class TestExtractCategory:
    def test_injury_keywords(self):
        assert extract_category("Player ruled out with injury") == "injury"
        assert extract_category("Striker sidelined") == "injury"

    def test_lineup_keywords(self):
        assert extract_category("Starting XI announced") == "lineup"
        assert extract_category("Coach confirms lineup") == "lineup"

    def test_form_keywords(self):
        assert extract_category("Team on winning streak") == "form"
        assert extract_category("Unbeaten in 5 games") == "form"

    def test_suspension_keywords(self):
        assert extract_category("Player suspended after red card") == "suspension"

    def test_default_general(self):
        assert extract_category("Match preview") == "general"


class TestExtractSentiment:
    def test_negative_keywords(self):
        assert extract_sentiment("Player injured and out") == "negative"
        assert extract_sentiment("Team struggling badly") == "negative"

    def test_positive_keywords(self):
        assert extract_sentiment("Star player returns fit") == "positive"
        assert extract_sentiment("Team confident and strong") == "positive"

    def test_default_neutral(self):
        assert extract_sentiment("Match scheduled for Sunday") == "neutral"


class TestCalculateConsensus:
    def test_clear_majority(self):
        tips = [
            TipsterPrediction(source="A", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="B", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="C", prediction="Draw", reasoning=""),
        ]
        assert "Home Win" in calculate_consensus(tips)
        assert "2/3" in calculate_consensus(tips)

    def test_mixed_opinions(self):
        tips = [
            TipsterPrediction(source="A", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="B", prediction="Draw", reasoning=""),
            TipsterPrediction(source="C", prediction="Away Win", reasoning=""),
        ]
        result = calculate_consensus(tips)
        assert "Mixed" in result or "split" in result.lower()

    def test_empty_tips(self):
        assert calculate_consensus([]) == "No predictions available"


class TestFetchMatchResearch:
    @pytest.mark.asyncio
    async def test_returns_match_research(self):
        result = await fetch_match_research(1, "FCSB", "CFR Cluj")

        assert result.match_id == 1
        assert result.home_team == "FCSB"
        assert result.away_team == "CFR Cluj"
        assert isinstance(result.news_items, list)
        assert isinstance(result.tipster_predictions, list)
        assert isinstance(result.fetched_at, datetime)
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/adapters/test_news_sentiment_adapter.py -v
```

Expected: FAIL with `ModuleNotFoundError`

**Step 3: Create the adapter**

Create `backend/app/adapters/news_sentiment_adapter.py`:

```python
"""News and sentiment research adapter.

Provides match research data including news and tipster predictions.
Current implementation uses mock data. Interface ready for real search API integration.
"""

import logging
import random
from datetime import datetime, timezone
from typing import Optional

from cachetools import TTLCache

from app.models.match import MatchResearch, NewsItem, TipsterPrediction

logger = logging.getLogger(__name__)

# Cache research for 30 minutes
_research_cache: TTLCache[str, MatchResearch] = TTLCache(maxsize=100, ttl=1800)

# Keywords for categorization
INJURY_KEYWORDS = ["injured", "injury", "ruled out", "doubt", "sidelined", "hamstring", "knee", "out"]
LINEUP_KEYWORDS = ["starting xi", "lineup", "starting", "bench", "rotation", "rested"]
FORM_KEYWORDS = ["winning streak", "unbeaten", "poor form", "lost last", "form", "streak"]
SUSPENSION_KEYWORDS = ["suspended", "red card", "ban", "suspension"]

# Keywords for sentiment
NEGATIVE_KEYWORDS = ["injured", "out", "doubt", "suspended", "poor", "struggling", "missing", "ruled out"]
POSITIVE_KEYWORDS = ["fit", "returns", "available", "confident", "strong", "streak", "back", "recovered"]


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
        summary = ", ".join(f"{c} {p}" for p, c in sorted(prediction_counts.items(), key=lambda x: -x[1]))
        return f"Mixed opinions ({summary})"


def _generate_mock_news(home_team: str, away_team: str) -> list[NewsItem]:
    """Generate mock news items for testing."""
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
            factors.append(f"{home_team if home_team.lower() in item.headline.lower() else away_team} has injury concerns")
        elif item.category == "form" and item.sentiment == "positive":
            factors.append(item.headline)

    if not factors:
        factors = [f"Head-to-head record favors {home_team}", f"{away_team} unbeaten in last 3 away matches"]

    return factors[:4]


async def fetch_match_research(
    match_id: int,
    home_team: str,
    away_team: str,
    force_refresh: bool = False,
) -> MatchResearch:
    """
    Fetch research data for a match.

    Currently returns mock data. Interface ready for real search API integration.

    Args:
        match_id: Match identifier
        home_team: Home team name
        away_team: Away team name
        force_refresh: If True, bypass cache

    Returns:
        MatchResearch with news and tipster predictions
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

    # TODO: Replace with real search API calls
    # news_query = f"{home_team} vs {away_team} injuries lineup team news"
    # tips_query = f"{home_team} vs {away_team} betting tips predictions"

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


def clear_research_cache() -> None:
    """Clear the research cache (useful for testing)."""
    _research_cache.clear()
```

**Step 4: Run tests**

```bash
pytest tests/adapters/test_news_sentiment_adapter.py -v
```

Expected: PASS (all tests)

**Step 5: Commit**

```bash
git add backend/app/adapters/news_sentiment_adapter.py backend/tests/adapters/test_news_sentiment_adapter.py
git commit -m "feat: add news sentiment adapter with mock data"
```

---

## Task 3: Backend API Endpoint

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_api_endpoints.py`

**Step 1: Write the failing test**

Add to `backend/tests/test_api_endpoints.py`:

```python
class TestResearchEndpoint:
    def test_get_match_research(self):
        response = client.get("/api/matches/1/research")
        assert response.status_code == 200
        data = response.json()
        assert "match_id" in data
        assert "news_items" in data
        assert "tipster_predictions" in data
        assert "consensus" in data
        assert "key_factors" in data

    def test_get_match_research_invalid_id(self):
        response = client.get("/api/matches/999/research")
        assert response.status_code == 404
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/test_api_endpoints.py::TestResearchEndpoint -v
```

Expected: FAIL with 404 (endpoint doesn't exist)

**Step 3: Add endpoint to main.py**

Add imports at top of `backend/app/main.py`:

```python
from app.adapters.news_sentiment_adapter import fetch_match_research
from app.models.match import MatchResearch
```

Add endpoint (after the analyze endpoint):

```python
@app.get("/api/matches/{match_id}/research", response_model=MatchResearch)
@limiter.limit("20/minute")
async def get_match_research(
    request: Request,
    match_id: int = Path(..., ge=1, description="Match ID"),
) -> MatchResearch:
    """
    Get research data for a match including news and tipster predictions.

    Returns cached data if available (30 min TTL).
    """
    try:
        matches = await get_matches()
        match = next((m for m in matches if m.id == match_id), None)

        if not match:
            raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

        research = await fetch_match_research(
            match_id=match_id,
            home_team=match.home_team,
            away_team=match.away_team,
        )

        return research

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching research for match {match_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch match research")
```

**Step 4: Run tests**

```bash
pytest tests/test_api_endpoints.py -v
```

Expected: PASS (all tests including new ones)

**Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_api_endpoints.py
git commit -m "feat: add /api/matches/{id}/research endpoint"
```

---

## Task 4: Frontend Types

**Files:**
- Modify: `frontend/src/types/index.ts`

**Step 1: Check existing types file**

Read current types to understand structure.

**Step 2: Add new types**

Add to `frontend/src/types/index.ts`:

```typescript
export interface NewsItem {
  headline: string;
  source: string;
  url: string;
  sentiment: "negative" | "neutral" | "positive";
  category: "injury" | "lineup" | "form" | "suspension" | "general";
}

export interface TipsterPrediction {
  source: string;
  prediction: string;
  confidence: "low" | "medium" | "high";
  reasoning: string;
}

export interface MatchResearch {
  match_id: number;
  home_team: string;
  away_team: string;
  news_items: NewsItem[];
  tipster_predictions: TipsterPrediction[];
  consensus: string;
  key_factors: string[];
  fetched_at: string;
  cached: boolean;
}
```

**Step 3: Commit**

```bash
git add frontend/src/types/index.ts
git commit -m "feat: add frontend types for match research"
```

---

## Task 5: Frontend API Service

**Files:**
- Modify: `frontend/src/services/api.ts`

**Step 1: Add fetch function**

Add to `frontend/src/services/api.ts`:

```typescript
import type { Match, AnalysisResult, MatchesResponse, MatchResearch } from "../types";

// ... existing code ...

export const fetchMatchResearch = async (
  matchId: number
): Promise<MatchResearch> => {
  const response = await api.get<MatchResearch>(`/matches/${matchId}/research`);
  return response.data;
};
```

**Step 2: Commit**

```bash
git add frontend/src/services/api.ts
git commit -m "feat: add fetchMatchResearch API function"
```

---

## Task 6: Frontend MatchResearch Page

**Files:**
- Create: `frontend/src/pages/MatchResearch.tsx`

**Step 1: Create the page component**

Create `frontend/src/pages/MatchResearch.tsx`:

```tsx
import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { fetchMatchResearch, fetchMatches, analyzeMatch } from "../services/api";
import type { Match, MatchResearch as MatchResearchType, AnalysisResult } from "../types";

function MatchResearchPage() {
  const { matchId } = useParams<{ matchId: string }>();
  const navigate = useNavigate();

  const [match, setMatch] = useState<Match | null>(null);
  const [research, setResearch] = useState<MatchResearchType | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      if (!matchId) return;

      setLoading(true);
      setError(null);

      try {
        const id = parseInt(matchId, 10);

        // Fetch all data in parallel
        const [matches, researchData, analysisData] = await Promise.all([
          fetchMatches(),
          fetchMatchResearch(id),
          analyzeMatch(id),
        ]);

        const foundMatch = matches.find((m) => m.id === id);
        if (!foundMatch) {
          setError("Match not found");
          return;
        }

        setMatch(foundMatch);
        setResearch(researchData);
        setAnalysis(analysisData);
      } catch (err) {
        setError("Failed to load match data");
        console.error(err);
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, [matchId]);

  const getSentimentIcon = (sentiment: string) => {
    switch (sentiment) {
      case "negative":
        return "🔴";
      case "positive":
        return "🟢";
      default:
        return "⚪";
    }
  };

  if (loading) {
    return (
      <div className="container mt-4">
        <div className="text-center">
          <div className="spinner-border" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
          <p className="mt-2">Loading research data...</p>
        </div>
      </div>
    );
  }

  if (error || !match || !research) {
    return (
      <div className="container mt-4">
        <div className="alert alert-danger">{error || "Failed to load data"}</div>
        <button className="btn btn-secondary" onClick={() => navigate("/")}>
          ← Back to Dashboard
        </button>
      </div>
    );
  }

  return (
    <div className="container mt-4">
      <button className="btn btn-outline-secondary mb-3" onClick={() => navigate("/")}>
        ← Back to Dashboard
      </button>

      <div className="card mb-4">
        <div className="card-body text-center">
          <h2>
            {match.home_team} vs {match.away_team}
          </h2>
          <p className="text-muted">{match.kickoff} • {match.league}</p>
        </div>
      </div>

      <div className="row mb-4">
        <div className="col-md-6">
          <div className="card h-100">
            <div className="card-header">Your Prediction</div>
            <div className="card-body">
              {analysis ? (
                <>
                  <p>Home: {(analysis.prediction.probabilities.home_win * 100).toFixed(0)}%</p>
                  <p>Draw: {(analysis.prediction.probabilities.draw * 100).toFixed(0)}%</p>
                  <p>Away: {(analysis.prediction.probabilities.away_win * 100).toFixed(0)}%</p>
                  <p className="mb-0">
                    <strong>xG: {analysis.prediction.expected_score}</strong>
                  </p>
                </>
              ) : (
                <p>Loading analysis...</p>
              )}
            </div>
          </div>
        </div>
        <div className="col-md-6">
          <div className="card h-100">
            <div className="card-header">Bookmaker Odds</div>
            <div className="card-body">
              <p>1: {match.odds["1"]}</p>
              <p>X: {match.odds["X"]}</p>
              <p>2: {match.odds["2"]}</p>
              {analysis && analysis.recommendation.ev > 0 && (
                <p className="text-success mb-0">
                  <strong>Value: +{analysis.recommendation.edge_percentage.toFixed(1)}% {analysis.recommendation.outcome}</strong>
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="card mb-4">
        <div className="card-header">📰 News & Team State</div>
        <div className="card-body">
          {research.news_items.length > 0 ? (
            <ul className="list-unstyled mb-0">
              {research.news_items.map((item, idx) => (
                <li key={idx} className="mb-2">
                  {getSentimentIcon(item.sentiment)} {item.headline}
                  <span className="text-muted ms-2">- {item.source}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted mb-0">No recent news found</p>
          )}
        </div>
      </div>

      <div className="card mb-4">
        <div className="card-header">💡 Tipster Predictions</div>
        <div className="card-body">
          {research.tipster_predictions.length > 0 ? (
            <>
              <ul className="list-unstyled">
                {research.tipster_predictions.map((tip, idx) => (
                  <li key={idx} className="mb-2">
                    <strong>{tip.source}:</strong> {tip.prediction}
                    {tip.reasoning && <span className="text-muted"> - "{tip.reasoning}"</span>}
                  </li>
                ))}
              </ul>
              <p className="mb-0">
                <strong>📊 {research.consensus}</strong>
              </p>
            </>
          ) : (
            <p className="text-muted mb-0">No predictions found</p>
          )}
        </div>
      </div>

      <div className="card mb-4">
        <div className="card-header">🔑 Key Factors</div>
        <div className="card-body">
          {research.key_factors.length > 0 ? (
            <ul className="mb-0">
              {research.key_factors.map((factor, idx) => (
                <li key={idx}>{factor}</li>
              ))}
            </ul>
          ) : (
            <p className="text-muted mb-0">No key factors identified</p>
          )}
        </div>
      </div>

      {research.cached && (
        <p className="text-muted text-center">
          <small>Data cached at {new Date(research.fetched_at).toLocaleString()}</small>
        </p>
      )}
    </div>
  );
}

export default MatchResearchPage;
```

**Step 2: Commit**

```bash
git add frontend/src/pages/MatchResearch.tsx
git commit -m "feat: add MatchResearch page component"
```

---

## Task 7: Frontend Routing

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/main.tsx`

**Step 1: Update main.tsx with router**

Replace `frontend/src/main.tsx`:

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { ClerkProvider } from "@clerk/clerk-react";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import "bootstrap/dist/css/bootstrap.min.css";

const PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

if (!PUBLISHABLE_KEY) {
  console.warn("Missing Clerk Publishable Key - auth will be disabled");
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      {PUBLISHABLE_KEY ? (
        <ClerkProvider publishableKey={PUBLISHABLE_KEY}>
          <App />
        </ClerkProvider>
      ) : (
        <App />
      )}
    </BrowserRouter>
  </React.StrictMode>
);
```

**Step 2: Update App.tsx with routes**

Replace `frontend/src/App.tsx`:

```tsx
import { useEffect } from "react";
import { Routes, Route } from "react-router-dom";
import {
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import Dashboard from "./pages/Dashboard";
import MatchResearch from "./pages/MatchResearch";
import { setTokenGetter } from "./services/api";
import "./App.css";

function AppContent() {
  return (
    <>
      <nav className="navbar navbar-dark bg-dark px-3">
        <span className="navbar-brand">Sports Betting Optimizer</span>
        <UserButton />
      </nav>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/match/:matchId" element={<MatchResearch />} />
      </Routes>
    </>
  );
}

function App() {
  const { getToken } = useAuth();

  useEffect(() => {
    setTokenGetter(getToken);
  }, [getToken]);

  return (
    <div className="App">
      <SignedOut>
        <div className="d-flex justify-content-center align-items-center min-vh-100">
          <SignIn />
        </div>
      </SignedOut>
      <SignedIn>
        <AppContent />
      </SignedIn>
    </div>
  );
}

export default App;
```

**Step 3: Install react-router-dom if not already installed**

```bash
cd frontend && pnpm add react-router-dom
```

**Step 4: Commit**

```bash
git add frontend/src/main.tsx frontend/src/App.tsx frontend/package.json frontend/pnpm-lock.yaml
git commit -m "feat: add routing for match research page"
```

---

## Task 8: Make Match Cards Clickable

**Files:**
- Modify: `frontend/src/components/MatchCard.tsx`

**Step 1: Add navigation to MatchCard**

Add import at top:

```tsx
import { useNavigate } from "react-router-dom";
```

Add hook inside component:

```tsx
const navigate = useNavigate();
```

Add click handler to the card:

```tsx
<div
  className="card h-100"
  style={{ cursor: "pointer" }}
  onClick={() => navigate(`/match/${match.id}`)}
>
```

**Step 2: Commit**

```bash
git add frontend/src/components/MatchCard.tsx
git commit -m "feat: make match cards clickable to navigate to research"
```

---

## Task 9: Final Verification

**Step 1: Run all backend tests**

```bash
cd backend && source venv/bin/activate
pytest --cov=app -v
```

Expected: All tests pass, coverage maintained at 80%+

**Step 2: Run all checks**

```bash
black --check app/ tests/
ruff check app/ tests/
mypy app/
```

Expected: All pass

**Step 3: Run frontend build**

```bash
cd frontend && pnpm build
```

Expected: Build succeeds

**Step 4: Manual test**

```bash
# Terminal 1: Start backend
cd backend && source venv/bin/activate && uvicorn app.main:app --reload

# Terminal 2: Start frontend
cd frontend && pnpm dev
```

Test flow:
1. Open http://localhost:5173
2. Click on any match card
3. Verify research page loads with news, tips, and key factors
4. Click "Back to Dashboard" to return

**Step 5: Final commit and push**

```bash
git push origin main
```

---

## Summary

| Task | Description | Files |
|------|-------------|-------|
| 1 | Backend models | `models/match.py`, `tests/test_research_models.py` |
| 2 | News sentiment adapter | `adapters/news_sentiment_adapter.py`, `tests/adapters/test_news_sentiment_adapter.py` |
| 3 | API endpoint | `main.py`, `tests/test_api_endpoints.py` |
| 4 | Frontend types | `types/index.ts` |
| 5 | Frontend API service | `services/api.ts` |
| 6 | MatchResearch page | `pages/MatchResearch.tsx` |
| 7 | Routing setup | `main.tsx`, `App.tsx` |
| 8 | Clickable match cards | `components/MatchCard.tsx` |
| 9 | Final verification | All files |

**Total commits:** 9
**Estimated time:** 1-2 hours
