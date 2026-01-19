# Worldwide Value Bets with Telegram Notifications - Design

## Overview

Expand the betting optimizer to scrape all Superbet football matches worldwide, filter for value bets using Dixon-Coles edge calculation, and deliver daily recommendations via Telegram with LLM-enhanced news context.

## Requirements

### Core Features
1. Scrape all Superbet football matches (not just Liga 1)
2. Calculate edge using Dixon-Coles model
3. Filter top 10 matches with edge >= 10%
4. Send daily Telegram notification at 9:00 AM Europe/Bucharest
5. Track results and send summary at midnight
6. UI shows value bets + full match list with on-demand analysis

### Configuration
| Setting | Value |
|---------|-------|
| Edge threshold | >= 10% |
| Max value bets | 10 |
| Daily budget | 50 RON (split equally) |
| Notification time | 9:00 AM Europe/Bucharest |
| Results check | Midnight Europe/Bucharest |
| Currency | RON |

## Architecture

### Daily Flow

```
9:00 AM Job:
┌─────────────────┐
│ Scrape Superbet │ (all football matches)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Dixon-Coles     │ (calculate edge for known teams)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Filter & Sort   │ (edge >= 10%, top 10)
└────────┬────────┘
         ▼
┌─────────────────┐
│ DeepSeek LLM    │ (news/injuries for top 10 only)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Store in DB     │ (recommendations table)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Send Telegram   │
└─────────────────┘

Midnight Job:
┌─────────────────┐
│ Fetch Results   │ (final scores API)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Update DB       │ (outcomes, profit/loss)
└────────┬────────┘
         ▼
┌─────────────────┐
│ Send Telegram   │ (results summary)
└─────────────────┘
```

### Components

1. **Superbet Scraper** - Expand to `/sport/fotbal` for all leagues
2. **Value Filter Service** - Dixon-Coles edge calculation + filtering
3. **Telegram Bot** - Send notifications via Bot API
4. **Scheduler** - APScheduler for daily jobs
5. **Database Tables** - Recommendations + outcomes tracking
6. **Results Checker** - Fetch match results from API
7. **UI** - Value bets view + all matches view with on-demand analysis

## Data Models

### Recommendation (new table)
```python
class Recommendation(Base):
    id: int
    match_id: int
    date: date
    home_team: str
    away_team: str
    league: str
    kickoff: datetime
    best_bet: str  # "Home" | "Draw" | "Away"
    odds: float
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    news_summary: str  # LLM-generated
    key_factors: list[str]

    # Results (filled after match)
    home_score: int | None
    away_score: int | None
    outcome: str | None  # "won" | "lost" | "void"
    profit_ron: float | None

    created_at: datetime
    result_checked_at: datetime | None
```

### Match (updated)
```python
class Match(BaseModel):
    # Existing fields...
    league: str  # NEW - e.g., "Premier League", "La Liga"

    # Value analysis (calculated on-demand or for top 10)
    best_bet: str | None
    edge_percent: float | None
    model_probability: float | None
    implied_probability: float | None
    news_summary: str | None
    key_factors: list[str] | None
    is_analyzed: bool = False
```

## Telegram Integration

### Bot Setup
- Token: `8437932177:AAHekvXT5PReNoFWTF-ZYBnmNmhuxmAs_DM`
- Chat ID: `-1003545336095`

### Message Formats

**Daily Value Bets (9 AM):**
```
🎯 Value Bets (Jan 20) - Budget: 50 RON

1. Arsenal vs Chelsea (15:00)
   📊 Home Win @ 2.10 | Edge: 15.2%
   💰 Stake: 5 RON → Win: 10.50 RON
   ⚠️ Chelsea: James, Fofana injured

2. Bayern vs Dortmund (18:30)
   📊 Home Win @ 1.75 | Edge: 11.3%
   💰 Stake: 5 RON → Win: 8.75 RON
   ℹ️ Bayern 5-game winning streak

[... up to 10 matches ...]

📈 Yesterday: 2/3 won (+23 RON)
```

**Results Summary (Midnight):**
```
📊 Results (Jan 19)

✅ Arsenal 2-1 Chelsea (Home @ 2.10)
   +5.50 RON

❌ Barcelona 1-2 Real Madrid (Draw @ 3.40)
   -5 RON

✅ Bayern 3-0 Dortmund (Home @ 1.75)
   +3.75 RON

Record: 2/3 (67%)
Day P/L: +4.25 RON
Month P/L: +127 RON
```

## UI Design

### Value Bets Tab (default)
- Shows top 10 pre-analyzed matches
- Includes edge %, stake, potential win
- News summary visible inline

### All Matches Tab
- Shows all scraped matches
- Edge % shown (Dixon-Coles runs on all known teams)
- "Analyze" button for on-demand LLM news fetch
- News only loaded when button clicked

### Match Card Layout
```
┌─────────────────────────────────────────┐
│ Premier League              15:00       │
│ Arsenal vs Chelsea                      │
│                                         │
│ 📊 Home Win @ 2.10 | Edge: 15.2%       │
│ 💰 Stake: 5 RON → Win: 10.50 RON       │
│                                         │
│ ⚠️ Chelsea: James, Fofana injured      │
│ ℹ️ Arsenal unbeaten in 8 home games    │
└─────────────────────────────────────────┘
```

## Edge Calculation

```python
# For each outcome (Home/Draw/Away):
implied_probability = 1 / odds
model_probability = dixon_coles_predict(home_team, away_team)
edge = model_probability - implied_probability

# Best bet = outcome with highest positive edge
# Only include if best_edge >= 0.10 (10%)
```

## Unknown Teams Handling

- Dixon-Coles requires historical data for team parameters
- Teams not in dataset: excluded from value filtering
- UI shows "Analysis unavailable" for unknown teams
- Coverage: Top European leagues (EPL, La Liga, Serie A, Bundesliga, Ligue 1, Liga 1)

## DeepSeek Usage

| Scenario | LLM Used |
|----------|----------|
| Daily top 10 analysis | Yes (automatic) |
| All matches list | No |
| User clicks "Analyze" | Yes (on-demand) |

**Estimated cost:** ~$0.18/month

## Results Checking

- Use free football API (e.g., football-data.org or API-Football free tier)
- Match by team names + date
- Update recommendation record with scores and outcome
- Calculate profit/loss based on stake and odds
