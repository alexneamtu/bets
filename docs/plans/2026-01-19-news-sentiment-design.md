# News & Sentiment Research Feature Design

## Overview

Add pre-match research capability showing news (injuries, lineups, form) and betting tipster predictions when viewing a match.

## Requirements

- **Use case**: Pre-match research - see news summary when analyzing a match
- **Data source**: Web search (Google/Bing) for real-time news and tips
- **Influencer tracking**: Basic version - search for betting tips/predictions and summarize
- **UI**: Separate detailed research page when clicking a match

## Architecture

### New Components

```
backend/app/
├── adapters/
│   └── news_sentiment_adapter.py    # Web search + parsing logic
├── models/
│   └── sentiment.py                 # Data models for news/tips (extend existing)
└── main.py                          # New endpoint: GET /api/matches/{id}/research

frontend/src/
├── pages/
│   └── MatchResearch.tsx            # New detailed research page
└── components/
    ├── NewsSection.tsx              # Injuries, lineup, team news
    └── TipsterSection.tsx           # Betting tips summary
```

### Data Flow

1. User clicks match on dashboard → navigates to `/match/{id}`
2. Frontend calls `GET /api/matches/{id}/research`
3. Backend performs 2 web searches:
   - `"{Home} vs {Away} injuries lineup news today"`
   - `"{Home} vs {Away} betting tips predictions"`
4. Backend parses results, extracts key info, returns structured response
5. Frontend displays in organized sections

### Caching

Results cached for 30 minutes per match to avoid excessive searches.

## Data Models

### Backend Models (sentiment.py)

```python
class NewsItem(BaseModel):
    headline: str        # "Messi ruled out with hamstring injury"
    source: str          # "ESPN"
    url: str             # Link to full article
    sentiment: str       # "negative", "neutral", "positive"
    category: str        # "injury", "lineup", "form", "general"

class TipsterPrediction(BaseModel):
    source: str          # "BettingExpert", "Reddit"
    prediction: str      # "Home Win", "Over 2.5"
    confidence: str      # "high", "medium", "low" (if available)
    reasoning: str       # Brief summary of their logic

class MatchResearch(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    news_items: list[NewsItem]
    tipster_predictions: list[TipsterPrediction]
    consensus: str       # "Home Win favored (4/6 tipsters)"
    key_factors: list[str]  # ["Home missing 2 starters", "Away on 5-game win streak"]
    fetched_at: datetime
    cached: bool
```

### API Response

`GET /api/matches/{id}/research`

```json
{
  "match_id": 1,
  "home_team": "FCSB",
  "away_team": "CFR Cluj",
  "news_items": [
    {
      "headline": "FCSB striker Keseru doubtful",
      "source": "Digisport",
      "url": "https://...",
      "category": "injury",
      "sentiment": "negative"
    }
  ],
  "tipster_predictions": [
    {
      "source": "BettingExpert",
      "prediction": "Draw",
      "confidence": "medium",
      "reasoning": "Both teams defensive"
    }
  ],
  "consensus": "Draw favored (3/5 tipsters)",
  "key_factors": [
    "FCSB missing key striker",
    "CFR unbeaten in 8 away games"
  ],
  "fetched_at": "2026-01-19T10:30:00Z",
  "cached": true
}
```

## Web Search & Parsing Logic

### Search Strategy

```python
async def fetch_match_research(home_team: str, away_team: str) -> MatchResearch:
    # Search 1: Team news
    news_query = f"{home_team} vs {away_team} injuries lineup team news"

    # Search 2: Betting predictions
    tips_query = f"{home_team} vs {away_team} betting tips predictions"
```

### Keyword Extraction for Categories

| Category | Keywords |
|----------|----------|
| `injury` | injured, ruled out, doubt, sidelined, hamstring, knee |
| `lineup` | starting XI, lineup, bench, rotation, rested |
| `form` | winning streak, unbeaten, poor form, lost last |
| `suspension` | suspended, red card, ban |

### Sentiment Detection

| Sentiment | Keywords |
|-----------|----------|
| `negative` | injured, out, doubt, suspended, poor, struggling |
| `positive` | fit, returns, available, confident, strong, streak |
| `neutral` | (default if no strong signals) |

### Consensus Calculation

- Count predictions by outcome (Home/Draw/Away)
- Report majority: "Home Win favored (4/6 tipsters)"
- If split: "Mixed opinions (2 Home, 2 Draw, 1 Away)"

## Frontend UI

### Match Research Page (`/match/{id}`)

```
┌─────────────────────────────────────────────────────────┐
│  ← Back to Dashboard                                    │
│                                                         │
│  FCSB  vs  CFR Cluj                                     │
│  Sunday 19:00 • Liga 1                                  │
│                                                         │
│  ┌─────────────────┐  ┌─────────────────┐              │
│  │ Your Prediction │  │ Bookmaker Odds  │              │
│  │ Home: 45%       │  │ 1: 2.10         │              │
│  │ Draw: 28%       │  │ X: 3.40         │              │
│  │ Away: 27%       │  │ 2: 3.20         │              │
│  │ xG: 1.4 - 1.1   │  │ Value: +8% Home │              │
│  └─────────────────┘  └─────────────────┘              │
│                                                         │
│  ══════════════════════════════════════════════════    │
│  📰 NEWS & TEAM STATE                                   │
│  ──────────────────────────────────────────────────    │
│  🔴 FCSB striker Keseru doubtful (injury)    - Digisport│
│  🟢 CFR's Deac returns from suspension       - GSP.ro   │
│  ⚪ Match moved to National Arena            - Sport.ro │
│                                                         │
│  ══════════════════════════════════════════════════    │
│  💡 TIPSTER PREDICTIONS                                 │
│  ──────────────────────────────────────────────────    │
│  BettingExpert: Draw - "Both teams defensive lately"    │
│  Reddit r/soccer: Home Win - "FCSB strong at home"      │
│  FootyTips: Under 2.5 - "Expect tight game"             │
│                                                         │
│  📊 Consensus: Draw slightly favored (2/4 tipsters)     │
│                                                         │
│  ══════════════════════════════════════════════════    │
│  🔑 KEY FACTORS                                         │
│  • FCSB missing key striker                             │
│  • CFR unbeaten in last 5 away matches                  │
│  • Head-to-head: 3 draws in last 5 meetings             │
└─────────────────────────────────────────────────────────┘
```

### Interaction

- Click match row on Dashboard → navigates to research page
- "Back to Dashboard" returns to main view
- Loading spinner while fetching research (may take 2-3 seconds for web searches)

## Implementation Notes

- Web search may have rate limits; implement caching (30 min TTL)
- Parse search results for headlines, snippets, and URLs
- Extract key information using keyword matching
- Handle cases where no relevant news found
- Consider adding "Refresh" button to force new search
