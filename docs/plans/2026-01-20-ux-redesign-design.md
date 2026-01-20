# UX Redesign: Daily Ticket Recommendation System

**Date:** 2026-01-20
**Status:** Draft
**Goal:** Transform complex multi-page app into simple daily ticket system with automatic tracking

---

## Problem Statement

Current UX issues:
- User flow confusion — hard to know what to do next or find things
- Tracking disconnected — no clear path from suggestions → outcomes → performance
- Too much manual intervention required
- Information overload with multiple pages and tabs

## Solution Overview

**Core concept:** The app becomes a "betting tipster" that:
1. Recommends exactly 2 tickets per day (Best Bet + Alternative)
2. Automatically tracks all outcomes
3. Proves its track record over time

**Zero user intervention required.** Users just observe the results.

---

## Information Architecture

### Before (Complex)
```
├── Dashboard (all matches with filters)
├── Value Bets
│   ├── Value Bets tab
│   ├── All Matches tab
│   ├── My Bets tab
│   ├── Ticket History tab
│   └── Recommended Tickets
└── Match Research (deep analysis)
```

### After (Simple)
```
├── Home (Today's Picks + Recent Results)
└── Track Record (Full History + Stats)
```

---

## Page Designs

### Home Page (Single Page App)

```
┌─────────────────────────────────────────────────────────┐
│  SPORTS BETTING OPTIMIZER                               │
│  ┌─────────────────────────────────────────────────┐   │
│  │ This week: +€127 (4/7 days profitable)          │   │
│  └─────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  🎯 TODAY'S PICKS                        Jan 20, 2026   │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │ ⭐ BEST BET                                      │   │
│  │                                                  │   │
│  │ 3-fold Accumulator              @4.82           │   │
│  │ ├─ Arsenal vs Chelsea      Home Win   @2.10     │   │
│  │ ├─ Liverpool vs City       Away Win   @1.85     │   │
│  │ └─ Bayern vs Dortmund      Over 2.5   @1.24     │   │
│  │                                                  │   │
│  │ Stake: €10 → Potential: €48.20                  │   │
│  │ Model confidence: 67%                           │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │ 🔄 ALTERNATIVE                                   │   │
│  │                                                  │   │
│  │ 2-fold Safer Pick               @2.94           │   │
│  │ ├─ Arsenal vs Chelsea      Home Win   @2.10     │   │
│  │ └─ Bayern vs Dortmund      Over 2.5   @1.40     │   │
│  │                                                  │   │
│  │ Stake: €10 → Potential: €29.40                  │   │
│  │ Model confidence: 78%                           │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
├─────────────────────────────────────────────────────────┤
│  📋 RECENT RESULTS                                      │
│                                                         │
│  Yesterday   ⭐ WON +€38.20   🔄 WON +€19.40           │
│  Jan 18      ⭐ LOST -€10     🔄 WON +€14.70           │
│  Jan 17      ⭐ WON +€52.30   🔄 LOST -€10             │
│                                                         │
│                              [View Full Track Record →] │
└─────────────────────────────────────────────────────────┘
```

### Track Record Page

```
┌─────────────────────────────────────────────────────────┐
│  ← TRACK RECORD                    [This Month ▼]       │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  BEST BET PERFORMANCE                                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │   +€847     │  │    58%      │  │   +28.2%    │     │
│  │  Total P/L  │  │  Win Rate   │  │    ROI      │     │
│  │             │  │  44/76 days │  │  on €3,000  │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│                                                         │
│  ALTERNATIVE PERFORMANCE                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │   +€412     │  │    64%      │  │   +13.7%    │     │
│  │  Total P/L  │  │  Win Rate   │  │    ROI      │     │
│  │             │  │  49/76 days │  │  on €3,000  │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│                                                         │
├─────────────────────────────────────────────────────────┤
│  📈 CUMULATIVE P/L                                      │
│  ┌─────────────────────────────────────────────────┐   │
│  │ €800 ──────────────────────────────────⭐ Best  │   │
│  │ €400 ─────────────────────────🔄 Alt           │   │
│  │   €0 ┬─────┬─────┬─────┬─────┬─────┬          │   │
│  │      Jan 1     Jan 10    Jan 20               │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
├─────────────────────────────────────────────────────────┤
│  📅 DAILY HISTORY                                       │
│                                                         │
│  Jan 20  ⏳ Pending     ⭐ 3-fold @4.82                 │
│                         🔄 2-fold @2.94                 │
│                                                         │
│  Jan 19  ✅ +€38.20     ⭐ 3-fold @4.82  WON            │
│          ✅ +€19.40     🔄 2-fold @2.94  WON            │
│                                                         │
│  Jan 18  ❌ -€10.00     ⭐ 4-fold @6.20  LOST (1 leg)   │
│          ✅ +€14.70     🔄 2-fold @2.47  WON            │
│                                                         │
│  [Load More...]                                         │
└─────────────────────────────────────────────────────────┘
```

---

## Telegram Integration

### Morning Message (Daily Picks)

```
🎯 Today's Picks — Jan 20

⭐ BEST BET (3-fold @4.82)
• Arsenal vs Chelsea — Home Win @2.10
• Liverpool vs City — Away Win @1.85
• Bayern vs Dortmund — Over 2.5 @1.24
Stake €10 → Win €48.20 | Confidence: 67%

🔄 ALTERNATIVE (2-fold @2.94)
• Arsenal vs Chelsea — Home Win @2.10
• Bayern vs Dortmund — Over 2.5 @1.40
Stake €10 → Win €29.40 | Confidence: 78%

Track record: 58% win rate, +€847 all-time
```

### Evening Message (Results)

```
📊 Results — Jan 20

⭐ BEST BET: ✅ WON +€38.20
✓ Arsenal 2-1 Chelsea
✓ Man City 2-1 Liverpool
✓ Bayern 3-2 Dortmund

🔄 ALTERNATIVE: ✅ WON +€19.40
✓ Arsenal 2-1 Chelsea
✓ Bayern 3-2 Dortmund

Today: +€57.60 | This week: +€127 | ROI: 28%
```

---

## Implementation Plan

### Phase 1: Backend — Daily Ticket System

1. **Create DailyPick model/table**
   - date (unique per day)
   - best_bet_ticket (JSON: selections, odds, stake, confidence)
   - alternative_ticket (JSON: selections, odds, stake, confidence)
   - best_bet_result (pending/won/lost/partial)
   - alternative_result (pending/won/lost/partial)
   - best_bet_pnl (decimal)
   - alternative_pnl (decimal)
   - created_at, updated_at

2. **Daily ticket generation job**
   - Run after match analysis completes
   - Select optimal ticket from value bets (highest combined edge + confidence)
   - Generate safer alternative (fewer legs, higher individual confidence)
   - Store as daily pick

3. **Results processing**
   - When results checker runs, match outcomes to daily picks
   - Calculate P/L for each ticket
   - Update daily pick record

4. **API endpoints**
   - GET /api/daily-picks/today — current day's tickets
   - GET /api/daily-picks/recent — last 7 days with results
   - GET /api/track-record — aggregated stats + full history

### Phase 2: Frontend — Simplified UI

1. **New Home component**
   - Fetch today's picks
   - Fetch recent results (7 days)
   - Display two ticket cards
   - Recent results list
   - Stats bar in header

2. **New TrackRecord component**
   - Stats cards (split by Best Bet / Alternative)
   - Cumulative P/L chart
   - Daily history list with pagination

3. **Remove/deprecate**
   - Dashboard.tsx
   - ValueBets.tsx (5-tab monster)
   - MatchResearch.tsx (or keep as hidden advanced feature)
   - MatchCard.tsx, ValueBetCard.tsx (replace with simpler TicketCard)

4. **Update routing**
   - / → Home (Today + Recent)
   - /track-record → Full history
   - /explorer → Match Explorer (secondary)
   - Remove old Dashboard, ValueBets routes

### Phase 3: Telegram Updates

1. **Update morning message format**
   - Two tickets with full details
   - Include track record summary

2. **Update results message format**
   - Show each leg outcome
   - Running totals (today, week, all-time)

3. **Timing**
   - Morning picks: after daily analysis job
   - Results: after all matches in daily pick have settled

---

## Components to Build

### Frontend
- `HomePage.tsx` — Main single-page view
- `TicketCard.tsx` — Reusable ticket display (Best Bet or Alternative)
- `RecentResults.tsx` — Last 7 days inline list
- `TrackRecordPage.tsx` — Full history view
- `StatsBar.tsx` — Persistent header stats
- `PLChart.tsx` — Cumulative profit/loss chart
- `MatchExplorer.tsx` — Searchable/filterable match list with on-demand analysis

### Backend
- `DailyPick` model
- `daily_pick_service.py` — Generation and result processing
- Daily pick API routes
- Updated Telegram message templates

---

## Success Metrics

- User can see today's recommendation in < 3 seconds
- User can answer "am I winning?" in < 5 seconds
- Zero clicks required to see daily picks
- One click to see full track record
- Telegram provides complete daily loop (picks + results)

---

---

## Match Explorer (Secondary Feature)

**Purpose:** Browse and analyze matches on demand. Reference tool for power users, separate from daily picks flow.

### Design

```
┌─────────────────────────────────────────────────────────┐
│  ← MATCH EXPLORER                                       │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  🔍 [Search teams...    ]  [⚽🎾 Sport ▼] [Status ▼]   │
│                                                         │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Today (24 matches)                                     │
│  ┌─────────────────────────────────────────────────┐   │
│  │ 15:00  Arsenal vs Chelsea         ⚽ Premier    │   │
│  │        [Analyze]                               │   │
│  ├─────────────────────────────────────────────────┤   │
│  │ 17:30  Liverpool vs Man City      ⚽ Premier    │   │
│  │        [Analyze]         ✓ Analyzed (12% edge) │   │
│  ├─────────────────────────────────────────────────┤   │
│  │ 19:00  Djokovic vs Nadal          🎾 ATP       │   │
│  │        [Analyze]                               │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Yesterday (31 matches)                                 │
│  ...                                                    │
│                                                         │
│  [Load More...]                                         │
└─────────────────────────────────────────────────────────┘
```

### Features
- Search by team name
- Filter by sport (Football/Tennis/All)
- Filter by status (Upcoming/Completed/All)
- "Analyze" button triggers on-demand analysis
- Shows if already analyzed + edge found
- Grouped by date
- Paginated with "Load More"

### Access
Subtle link in footer or settings area — not in main navigation. This is a power user/reference feature.

```
┌──────────────────────────────────────────────────────┐
│  SPORTS BETTING OPTIMIZER              [⚙️] [👤]     │
├──────────────────────────────────────────────────────┤
│  [🎯 Today]              [📊 Track Record]           │
│                                                      │
│                              [🔍 Match Explorer]     │ ← subtle link
└──────────────────────────────────────────────────────┘
```

### Implementation
- Reuses existing `/api/matches` endpoint with filters
- Reuses existing analyze functionality
- New route: `/explorer`
- New component: `MatchExplorer.tsx`
- Simple table/list component with search input and filter dropdowns

---

## Out of Scope (for now)

- Personal bet tracking ("I followed this one")
- Match research deep dive (detailed news, tipster analysis)
- Multiple ticket strategies beyond Best/Alternative
- User-configurable stake amounts (use fixed €10 for tracking)
