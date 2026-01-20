# UX Redesign Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Transform the app into a simple daily ticket recommendation system with automatic tracking.

**Architecture:** Two daily tickets (Best Bet + Alternative) generated automatically, stored in database, displayed on a single-page home view. Track Record page shows historical performance. Match Explorer provides secondary access to all scraped matches.

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TypeScript + Bootstrap (frontend), existing Clerk auth.

---

## Task 1: Create DailyPick Database Model

**Files:**
- Modify: `backend/app/db/models.py`
- Create: `backend/app/db/migrations/` (if using alembic) or auto-create tables

**Step 1: Add DailyPick model to models.py**

Add after the `Recommendation` class (~line 120):

```python
class DailyPick(Base):
    """Daily ticket picks - one Best Bet and one Alternative per day."""

    __tablename__ = "daily_picks"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, unique=True, nullable=False, index=True)

    # Best Bet ticket
    best_bet_selections = Column(Text, nullable=False)  # JSON string
    best_bet_odds = Column(Float, nullable=False)
    best_bet_stake = Column(Float, nullable=False, default=10.0)
    best_bet_confidence = Column(Float, nullable=True)
    best_bet_result = Column(String(20), default="pending")  # pending/won/lost/partial
    best_bet_pnl = Column(Float, nullable=True)

    # Alternative ticket
    alt_selections = Column(Text, nullable=False)  # JSON string
    alt_odds = Column(Float, nullable=False)
    alt_stake = Column(Float, nullable=False, default=10.0)
    alt_confidence = Column(Float, nullable=True)
    alt_result = Column(String(20), default="pending")  # pending/won/lost/partial
    alt_pnl = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

**Step 2: Run tests to verify model doesn't break anything**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest -x -q`
Expected: All tests pass

**Step 3: Commit**

```bash
git add backend/app/db/models.py
git commit -m "feat: add DailyPick model for tracking daily ticket recommendations"
```

---

## Task 2: Create DailyPick Repository

**Files:**
- Create: `backend/app/repositories/daily_pick_repository.py`
- Create: `backend/app/repositories/test_daily_pick_repository.py`

**Step 1: Write the repository tests**

Create `backend/app/repositories/test_daily_pick_repository.py`:

```python
import pytest
from datetime import date, datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.repositories.daily_pick_repository import (
    save_daily_pick,
    get_daily_pick_by_date,
    get_recent_daily_picks,
    update_daily_pick_results,
    get_track_record_stats,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def sample_selections():
    return [
        {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1", "odds": 2.10, "edge_percent": 12.4},
        {"home_team": "Liverpool", "away_team": "Man City", "bet_code": "2", "odds": 1.85, "edge_percent": 9.2},
    ]


class TestSaveDailyPick:
    @pytest.mark.asyncio
    async def test_creates_new_daily_pick(self, mock_session, sample_selections):
        mock_session.execute.return_value.scalar_one_or_none = MagicMock(return_value=None)

        result = await save_daily_pick(
            session=mock_session,
            pick_date=date(2026, 1, 20),
            best_bet_selections=sample_selections,
            best_bet_odds=3.89,
            best_bet_confidence=0.67,
            alt_selections=sample_selections[:1],
            alt_odds=2.10,
            alt_confidence=0.78,
        )

        mock_session.commit.assert_called_once()


class TestGetDailyPickByDate:
    @pytest.mark.asyncio
    async def test_returns_pick_for_date(self, mock_session):
        mock_pick = MagicMock()
        mock_pick.date = date(2026, 1, 20)
        mock_pick.best_bet_selections = json.dumps([{"home_team": "Arsenal"}])
        mock_session.execute.return_value.scalar_one_or_none = MagicMock(return_value=mock_pick)

        result = await get_daily_pick_by_date(mock_session, date(2026, 1, 20))

        assert result is not None
        assert result.date == date(2026, 1, 20)


class TestGetRecentDailyPicks:
    @pytest.mark.asyncio
    async def test_returns_limited_picks(self, mock_session):
        mock_picks = [MagicMock() for _ in range(7)]
        mock_session.execute.return_value.scalars.return_value.all = MagicMock(return_value=mock_picks)

        result = await get_recent_daily_picks(mock_session, limit=7)

        assert len(result) == 7


class TestGetTrackRecordStats:
    @pytest.mark.asyncio
    async def test_calculates_stats_correctly(self, mock_session):
        # Mock picks with results
        mock_picks = [
            MagicMock(best_bet_result="won", best_bet_pnl=38.20, best_bet_stake=10.0,
                     alt_result="won", alt_pnl=19.40, alt_stake=10.0),
            MagicMock(best_bet_result="lost", best_bet_pnl=-10.0, best_bet_stake=10.0,
                     alt_result="won", alt_pnl=14.70, alt_stake=10.0),
        ]
        mock_session.execute.return_value.scalars.return_value.all = MagicMock(return_value=mock_picks)

        stats = await get_track_record_stats(mock_session)

        assert "best_bet" in stats
        assert "alternative" in stats
        assert stats["best_bet"]["total_picks"] == 2
```

**Step 2: Run tests to verify they fail**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest app/repositories/test_daily_pick_repository.py -v`
Expected: FAIL (module not found)

**Step 3: Create the repository implementation**

Create `backend/app/repositories/daily_pick_repository.py`:

```python
"""Repository for DailyPick database operations."""

from datetime import date
from typing import Optional
import json

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DailyPick


async def save_daily_pick(
    session: AsyncSession,
    pick_date: date,
    best_bet_selections: list[dict],
    best_bet_odds: float,
    best_bet_confidence: float,
    alt_selections: list[dict],
    alt_odds: float,
    alt_confidence: float,
    stake: float = 10.0,
) -> DailyPick:
    """Save or update daily pick for a given date."""

    # Check if pick already exists for this date
    stmt = select(DailyPick).where(DailyPick.date == pick_date)
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Update existing
        existing.best_bet_selections = json.dumps(best_bet_selections)
        existing.best_bet_odds = best_bet_odds
        existing.best_bet_confidence = best_bet_confidence
        existing.alt_selections = json.dumps(alt_selections)
        existing.alt_odds = alt_odds
        existing.alt_confidence = alt_confidence
        pick = existing
    else:
        # Create new
        pick = DailyPick(
            date=pick_date,
            best_bet_selections=json.dumps(best_bet_selections),
            best_bet_odds=best_bet_odds,
            best_bet_stake=stake,
            best_bet_confidence=best_bet_confidence,
            alt_selections=json.dumps(alt_selections),
            alt_odds=alt_odds,
            alt_stake=stake,
            alt_confidence=alt_confidence,
        )
        session.add(pick)

    await session.commit()
    await session.refresh(pick)
    return pick


async def get_daily_pick_by_date(
    session: AsyncSession,
    pick_date: date,
) -> Optional[DailyPick]:
    """Get daily pick for a specific date."""
    stmt = select(DailyPick).where(DailyPick.date == pick_date)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_recent_daily_picks(
    session: AsyncSession,
    limit: int = 7,
) -> list[DailyPick]:
    """Get recent daily picks ordered by date descending."""
    stmt = select(DailyPick).order_by(desc(DailyPick.date)).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_daily_pick_results(
    session: AsyncSession,
    pick_date: date,
    best_bet_result: str,
    best_bet_pnl: float,
    alt_result: str,
    alt_pnl: float,
) -> Optional[DailyPick]:
    """Update results for a daily pick."""
    pick = await get_daily_pick_by_date(session, pick_date)
    if not pick:
        return None

    pick.best_bet_result = best_bet_result
    pick.best_bet_pnl = best_bet_pnl
    pick.alt_result = alt_result
    pick.alt_pnl = alt_pnl

    await session.commit()
    await session.refresh(pick)
    return pick


async def get_track_record_stats(
    session: AsyncSession,
    days: Optional[int] = None,
) -> dict:
    """Calculate track record statistics."""
    if days:
        from datetime import timedelta
        cutoff = date.today() - timedelta(days=days)
        stmt = select(DailyPick).where(DailyPick.date >= cutoff)
    else:
        stmt = select(DailyPick)

    result = await session.execute(stmt)
    picks = list(result.scalars().all())

    # Calculate stats for best bet
    best_bet_picks = [p for p in picks if p.best_bet_result != "pending"]
    best_bet_wins = len([p for p in best_bet_picks if p.best_bet_result == "won"])
    best_bet_total_pnl = sum(p.best_bet_pnl or 0 for p in best_bet_picks)
    best_bet_total_staked = sum(p.best_bet_stake for p in best_bet_picks)

    # Calculate stats for alternative
    alt_picks = [p for p in picks if p.alt_result != "pending"]
    alt_wins = len([p for p in alt_picks if p.alt_result == "won"])
    alt_total_pnl = sum(p.alt_pnl or 0 for p in alt_picks)
    alt_total_staked = sum(p.alt_stake for p in alt_picks)

    return {
        "best_bet": {
            "total_picks": len(best_bet_picks),
            "wins": best_bet_wins,
            "win_rate": best_bet_wins / len(best_bet_picks) if best_bet_picks else 0,
            "total_pnl": best_bet_total_pnl,
            "total_staked": best_bet_total_staked,
            "roi": best_bet_total_pnl / best_bet_total_staked if best_bet_total_staked else 0,
        },
        "alternative": {
            "total_picks": len(alt_picks),
            "wins": alt_wins,
            "win_rate": alt_wins / len(alt_picks) if alt_picks else 0,
            "total_pnl": alt_total_pnl,
            "total_staked": alt_total_staked,
            "roi": alt_total_pnl / alt_total_staked if alt_total_staked else 0,
        },
    }
```

**Step 4: Run tests to verify they pass**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest app/repositories/test_daily_pick_repository.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/app/repositories/daily_pick_repository.py backend/app/repositories/test_daily_pick_repository.py
git commit -m "feat: add DailyPick repository with CRUD and stats"
```

---

## Task 3: Create DailyPick Service

**Files:**
- Create: `backend/app/services/daily_pick_service.py`
- Create: `backend/app/services/test_daily_pick_service.py`

**Step 1: Write the service tests**

Create `backend/app/services/test_daily_pick_service.py`:

```python
import pytest
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.daily_pick_service import (
    generate_daily_picks,
    calculate_ticket_result,
)


class TestGenerateDailyPicks:
    def test_selects_best_bet_from_value_bets(self):
        value_bets = [
            {"match_id": 1, "home_team": "Arsenal", "away_team": "Chelsea",
             "best_bet": "Home", "odds": 2.10, "edge_percent": 12.4, "model_probability": 0.55},
            {"match_id": 2, "home_team": "Liverpool", "away_team": "Man City",
             "best_bet": "Away", "odds": 1.85, "edge_percent": 9.2, "model_probability": 0.60},
            {"match_id": 3, "home_team": "Bayern", "away_team": "Dortmund",
             "best_bet": "Home", "odds": 1.40, "edge_percent": 6.5, "model_probability": 0.75},
        ]

        best_bet, alternative = generate_daily_picks(value_bets, max_legs=3)

        # Best bet should have highest combined edge
        assert len(best_bet["selections"]) <= 3
        assert best_bet["combined_odds"] > 1.0

        # Alternative should be safer (fewer legs or higher confidence)
        assert len(alternative["selections"]) <= len(best_bet["selections"])


class TestCalculateTicketResult:
    def test_won_ticket(self):
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
            {"home_team": "Liverpool", "away_team": "Man City", "bet_code": "2"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 2, "away_score": 1},  # Home win
            ("Liverpool", "Man City"): {"home_score": 1, "away_score": 2},  # Away win
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "won"
        assert legs_won == 2

    def test_lost_ticket(self):
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 0, "away_score": 1},  # Away win
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "lost"
        assert legs_won == 0

    def test_pending_ticket(self):
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
        ]
        match_results = {}  # No results yet

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "pending"
```

**Step 2: Run tests to verify they fail**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest app/services/test_daily_pick_service.py -v`
Expected: FAIL

**Step 3: Create the service implementation**

Create `backend/app/services/daily_pick_service.py`:

```python
"""Service for generating and managing daily ticket picks."""

from datetime import date
from typing import Optional
import json

from app.db.models import DailyPick


def generate_daily_picks(
    value_bets: list[dict],
    max_legs: int = 3,
    stake: float = 10.0,
) -> tuple[dict, dict]:
    """
    Generate Best Bet and Alternative tickets from value bets.

    Best Bet: Highest combined edge, up to max_legs selections
    Alternative: Safer option with fewer legs or higher confidence
    """
    if not value_bets:
        return _empty_ticket(stake), _empty_ticket(stake)

    # Sort by edge percentage descending
    sorted_bets = sorted(value_bets, key=lambda x: x.get("edge_percent", 0), reverse=True)

    # Best Bet: Top N by edge
    best_bet_selections = []
    for bet in sorted_bets[:max_legs]:
        best_bet_selections.append({
            "home_team": bet.get("home_team") or bet.get("player1"),
            "away_team": bet.get("away_team") or bet.get("player2"),
            "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
            "odds": bet.get("odds", 1.0),
            "edge_percent": bet.get("edge_percent", 0),
            "match_id": bet.get("match_id"),
        })

    best_bet_odds = _calculate_combined_odds(best_bet_selections)
    best_bet_confidence = _calculate_confidence(best_bet_selections, value_bets)

    # Alternative: Top 2 with highest model probability (safer)
    by_probability = sorted(
        value_bets,
        key=lambda x: x.get("model_probability", 0),
        reverse=True
    )

    alt_selections = []
    for bet in by_probability[:2]:
        alt_selections.append({
            "home_team": bet.get("home_team") or bet.get("player1"),
            "away_team": bet.get("away_team") or bet.get("player2"),
            "bet_code": _normalize_bet_code(bet.get("best_bet", "")),
            "odds": bet.get("odds", 1.0),
            "edge_percent": bet.get("edge_percent", 0),
            "match_id": bet.get("match_id"),
        })

    alt_odds = _calculate_combined_odds(alt_selections)
    alt_confidence = _calculate_confidence(alt_selections, value_bets)

    best_bet = {
        "selections": best_bet_selections,
        "combined_odds": round(best_bet_odds, 2),
        "stake": stake,
        "potential_win": round(stake * best_bet_odds, 2),
        "confidence": round(best_bet_confidence, 2),
    }

    alternative = {
        "selections": alt_selections,
        "combined_odds": round(alt_odds, 2),
        "stake": stake,
        "potential_win": round(stake * alt_odds, 2),
        "confidence": round(alt_confidence, 2),
    }

    return best_bet, alternative


def calculate_ticket_result(
    selections: list[dict],
    match_results: dict[tuple[str, str], dict],
) -> tuple[str, int]:
    """
    Calculate ticket result based on match outcomes.

    Returns: (result_status, legs_won)
    - result_status: "won", "lost", "pending", "partial"
    """
    if not selections:
        return "pending", 0

    legs_won = 0
    legs_pending = 0

    for sel in selections:
        home = sel.get("home_team", "")
        away = sel.get("away_team", "")
        bet_code = sel.get("bet_code", "")

        result = match_results.get((home, away))
        if not result:
            legs_pending += 1
            continue

        home_score = result.get("home_score", 0)
        away_score = result.get("away_score", 0)

        # Determine if bet won
        bet_won = False
        if bet_code == "1" and home_score > away_score:
            bet_won = True
        elif bet_code == "X" and home_score == away_score:
            bet_won = True
        elif bet_code == "2" and away_score > home_score:
            bet_won = True

        if bet_won:
            legs_won += 1

    total_legs = len(selections)
    legs_lost = total_legs - legs_won - legs_pending

    if legs_pending > 0:
        return "pending", legs_won
    elif legs_lost > 0:
        return "lost", legs_won
    else:
        return "won", legs_won


def calculate_pnl(
    result: str,
    stake: float,
    combined_odds: float,
) -> float:
    """Calculate profit/loss for a ticket."""
    if result == "won":
        return round(stake * (combined_odds - 1), 2)
    elif result == "lost":
        return -stake
    else:
        return 0.0


def format_daily_pick_for_api(pick: DailyPick) -> dict:
    """Format DailyPick model for API response."""
    return {
        "date": pick.date.isoformat(),
        "best_bet": {
            "selections": json.loads(pick.best_bet_selections),
            "combined_odds": pick.best_bet_odds,
            "stake": pick.best_bet_stake,
            "potential_win": round(pick.best_bet_stake * pick.best_bet_odds, 2),
            "confidence": pick.best_bet_confidence,
            "result": pick.best_bet_result,
            "pnl": pick.best_bet_pnl,
        },
        "alternative": {
            "selections": json.loads(pick.alt_selections),
            "combined_odds": pick.alt_odds,
            "stake": pick.alt_stake,
            "potential_win": round(pick.alt_stake * pick.alt_odds, 2),
            "confidence": pick.alt_confidence,
            "result": pick.alt_result,
            "pnl": pick.alt_pnl,
        },
    }


def _normalize_bet_code(bet: str) -> str:
    """Normalize bet code to 1/X/2 format."""
    bet_lower = bet.lower()
    if bet_lower in ("home", "1", "player 1"):
        return "1"
    elif bet_lower in ("draw", "x"):
        return "X"
    elif bet_lower in ("away", "2", "player 2"):
        return "2"
    return bet


def _calculate_combined_odds(selections: list[dict]) -> float:
    """Calculate combined odds for accumulator."""
    if not selections:
        return 1.0
    odds = 1.0
    for sel in selections:
        odds *= sel.get("odds", 1.0)
    return odds


def _calculate_confidence(selections: list[dict], all_bets: list[dict]) -> float:
    """Calculate confidence based on model probabilities."""
    if not selections:
        return 0.0

    # Create lookup by match_id
    prob_lookup = {
        b.get("match_id"): b.get("model_probability", 0.5)
        for b in all_bets
    }

    # Combined probability
    combined = 1.0
    for sel in selections:
        prob = prob_lookup.get(sel.get("match_id"), 0.5)
        combined *= prob

    return combined


def _empty_ticket(stake: float) -> dict:
    """Return empty ticket structure."""
    return {
        "selections": [],
        "combined_odds": 1.0,
        "stake": stake,
        "potential_win": stake,
        "confidence": 0.0,
    }
```

**Step 4: Run tests to verify they pass**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest app/services/test_daily_pick_service.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/app/services/daily_pick_service.py backend/app/services/test_daily_pick_service.py
git commit -m "feat: add DailyPick service for generating and tracking tickets"
```

---

## Task 4: Add Daily Picks API Endpoints

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/app/models/match.py` (add response models)

**Step 1: Add Pydantic response models**

Add to `backend/app/models/match.py`:

```python
class DailyPickSelection(BaseModel):
    """Single selection in a daily pick ticket."""
    home_team: str
    away_team: str
    bet_code: str  # "1", "X", "2"
    odds: float
    edge_percent: float
    match_id: Optional[int] = None


class DailyPickTicket(BaseModel):
    """Single ticket (Best Bet or Alternative)."""
    selections: list[DailyPickSelection]
    combined_odds: float
    stake: float
    potential_win: float
    confidence: Optional[float] = None
    result: str = "pending"  # pending/won/lost
    pnl: Optional[float] = None


class DailyPickResponse(BaseModel):
    """Response for a single day's picks."""
    date: str
    best_bet: DailyPickTicket
    alternative: DailyPickTicket


class RecentPicksResponse(BaseModel):
    """Response for recent daily picks."""
    picks: list[DailyPickResponse]
    this_week_pnl: float
    days_profitable: int
    total_days: int


class TrackRecordStats(BaseModel):
    """Statistics for a ticket type."""
    total_picks: int
    wins: int
    win_rate: float
    total_pnl: float
    total_staked: float
    roi: float


class TrackRecordResponse(BaseModel):
    """Full track record response."""
    best_bet: TrackRecordStats
    alternative: TrackRecordStats
    daily_history: list[DailyPickResponse]
```

**Step 2: Add API endpoints to main.py**

Add after the existing `/api/tickets/results` endpoint:

```python
from app.repositories.daily_pick_repository import (
    get_daily_pick_by_date,
    get_recent_daily_picks,
    get_track_record_stats,
)
from app.services.daily_pick_service import format_daily_pick_for_api
from app.models.match import (
    DailyPickResponse,
    RecentPicksResponse,
    TrackRecordResponse,
)


@app.get("/api/daily-picks/today", response_model=DailyPickResponse)
@limiter.limit("30/minute")
async def get_todays_picks(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    """Get today's daily picks (Best Bet + Alternative)."""
    from datetime import date

    pick = await get_daily_pick_by_date(session, date.today())
    if not pick:
        raise HTTPException(status_code=404, detail="No picks for today yet")

    return format_daily_pick_for_api(pick)


@app.get("/api/daily-picks/recent", response_model=RecentPicksResponse)
@limiter.limit("30/minute")
async def get_recent_picks(
    request: Request,
    limit: int = Query(default=7, ge=1, le=30),
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    """Get recent daily picks with summary stats."""
    from datetime import date, timedelta

    picks = await get_recent_daily_picks(session, limit)
    formatted = [format_daily_pick_for_api(p) for p in picks]

    # Calculate this week stats
    week_ago = date.today() - timedelta(days=7)
    week_picks = [p for p in picks if p.date >= week_ago]
    week_pnl = sum(
        (p.best_bet_pnl or 0) + (p.alt_pnl or 0)
        for p in week_picks
        if p.best_bet_result != "pending"
    )
    days_profitable = len([
        p for p in week_picks
        if p.best_bet_result != "pending"
        and ((p.best_bet_pnl or 0) + (p.alt_pnl or 0)) > 0
    ])

    return {
        "picks": formatted,
        "this_week_pnl": round(week_pnl, 2),
        "days_profitable": days_profitable,
        "total_days": len([p for p in week_picks if p.best_bet_result != "pending"]),
    }


@app.get("/api/track-record", response_model=TrackRecordResponse)
@limiter.limit("30/minute")
async def get_track_record(
    request: Request,
    days: Optional[int] = Query(default=None, ge=1, le=365),
    limit: int = Query(default=30, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    """Get full track record with stats and history."""
    stats = await get_track_record_stats(session, days)
    picks = await get_recent_daily_picks(session, limit)
    formatted = [format_daily_pick_for_api(p) for p in picks]

    return {
        "best_bet": stats["best_bet"],
        "alternative": stats["alternative"],
        "daily_history": formatted,
    }
```

**Step 3: Run all backend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest -x -q`
Expected: All pass

**Step 4: Commit**

```bash
git add backend/app/main.py backend/app/models/match.py
git commit -m "feat: add daily picks API endpoints"
```

---

## Task 5: Update Value Bets Job to Generate Daily Picks

**Files:**
- Modify: `backend/app/main.py` (the trigger_value_bets_job function)

**Step 1: Update the job to save daily picks**

Find the `trigger_value_bets_job` function and update to save daily picks after generating value bets:

```python
# Add import at top
from app.repositories.daily_pick_repository import save_daily_pick
from app.services.daily_pick_service import generate_daily_picks

# Inside the async job function, after value bets are generated:
# (find where value_bets_response is created)

# Generate and save daily picks
if value_bets_response.get("value_bets"):
    all_bets = value_bets_response.get("value_bets", [])

    # Add tennis bets if present
    if "tennis_value_bets" in value_bets_response:
        all_bets.extend(value_bets_response["tennis_value_bets"])

    best_bet, alternative = generate_daily_picks(all_bets, max_legs=3, stake=10.0)

    await save_daily_pick(
        session=session,
        pick_date=date.today(),
        best_bet_selections=best_bet["selections"],
        best_bet_odds=best_bet["combined_odds"],
        best_bet_confidence=best_bet["confidence"],
        alt_selections=alternative["selections"],
        alt_odds=alternative["combined_odds"],
        alt_confidence=alternative["confidence"],
    )
```

**Step 2: Run backend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest -x -q`
Expected: All pass

**Step 3: Commit**

```bash
git add backend/app/main.py
git commit -m "feat: generate daily picks when value bets job runs"
```

---

## Task 6: Update Results Checker to Update Daily Picks

**Files:**
- Modify: `backend/app/main.py` (the results checker job)

**Step 1: Update results checker to update daily pick results**

Add to the results checker job after match results are processed:

```python
# Add import
from app.repositories.daily_pick_repository import get_daily_pick_by_date, update_daily_pick_results
from app.services.daily_pick_service import calculate_ticket_result, calculate_pnl
import json

# Inside the results checker, after match results are fetched:
# Update daily picks for recent dates (last 7 days)
from datetime import timedelta

for days_ago in range(7):
    check_date = date.today() - timedelta(days=days_ago)
    pick = await get_daily_pick_by_date(session, check_date)

    if not pick or pick.best_bet_result not in ("pending",):
        continue

    # Build match results lookup
    # (use the match_results dict that was built for recommendations)

    # Check best bet
    best_selections = json.loads(pick.best_bet_selections)
    best_result, best_legs = calculate_ticket_result(best_selections, match_results)
    best_pnl = calculate_pnl(best_result, pick.best_bet_stake, pick.best_bet_odds)

    # Check alternative
    alt_selections = json.loads(pick.alt_selections)
    alt_result, alt_legs = calculate_ticket_result(alt_selections, match_results)
    alt_pnl = calculate_pnl(alt_result, pick.alt_stake, pick.alt_odds)

    # Only update if both have results (not pending)
    if best_result != "pending" and alt_result != "pending":
        await update_daily_pick_results(
            session=session,
            pick_date=check_date,
            best_bet_result=best_result,
            best_bet_pnl=best_pnl,
            alt_result=alt_result,
            alt_pnl=alt_pnl,
        )
```

**Step 2: Run backend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest -x -q`
Expected: All pass

**Step 3: Commit**

```bash
git add backend/app/main.py
git commit -m "feat: update daily picks results in checker job"
```

---

## Task 7: Create Frontend Types for Daily Picks

**Files:**
- Modify: `frontend/src/types/index.ts`

**Step 1: Add TypeScript interfaces**

Add to `frontend/src/types/index.ts`:

```typescript
// Daily Picks Types
export interface DailyPickSelection {
  home_team: string;
  away_team: string;
  bet_code: string;  // "1", "X", "2"
  odds: number;
  edge_percent: number;
  match_id?: number;
}

export interface DailyPickTicket {
  selections: DailyPickSelection[];
  combined_odds: number;
  stake: number;
  potential_win: number;
  confidence?: number;
  result: 'pending' | 'won' | 'lost';
  pnl?: number;
}

export interface DailyPick {
  date: string;
  best_bet: DailyPickTicket;
  alternative: DailyPickTicket;
}

export interface RecentPicksResponse {
  picks: DailyPick[];
  this_week_pnl: number;
  days_profitable: number;
  total_days: number;
}

export interface TrackRecordStats {
  total_picks: number;
  wins: number;
  win_rate: number;
  total_pnl: number;
  total_staked: number;
  roi: number;
}

export interface TrackRecordResponse {
  best_bet: TrackRecordStats;
  alternative: TrackRecordStats;
  daily_history: DailyPick[];
}
```

**Step 2: Run frontend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm test -- --run`
Expected: All pass

**Step 3: Commit**

```bash
git add frontend/src/types/index.ts
git commit -m "feat: add TypeScript types for daily picks"
```

---

## Task 8: Add API Functions for Daily Picks

**Files:**
- Modify: `frontend/src/services/api.ts`

**Step 1: Add API functions**

Add to `frontend/src/services/api.ts`:

```typescript
import { DailyPick, RecentPicksResponse, TrackRecordResponse } from '../types';

export const fetchTodaysPicks = async (): Promise<DailyPick> => {
  const response = await api.get('/api/daily-picks/today');
  return response.data;
};

export const fetchRecentPicks = async (limit: number = 7): Promise<RecentPicksResponse> => {
  const response = await api.get('/api/daily-picks/recent', {
    params: { limit },
  });
  return response.data;
};

export const fetchTrackRecord = async (
  days?: number,
  limit: number = 30
): Promise<TrackRecordResponse> => {
  const response = await api.get('/api/track-record', {
    params: { days, limit },
  });
  return response.data;
};
```

**Step 2: Run frontend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm test -- --run`
Expected: All pass

**Step 3: Commit**

```bash
git add frontend/src/services/api.ts
git commit -m "feat: add API functions for daily picks"
```

---

## Task 9: Create TicketCard Component

**Files:**
- Create: `frontend/src/components/TicketCard.tsx`
- Create: `frontend/src/components/__tests__/TicketCard.test.tsx`

**Step 1: Write the component test**

Create `frontend/src/components/__tests__/TicketCard.test.tsx`:

```typescript
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import TicketCard from '../TicketCard';
import { DailyPickTicket } from '../../types';

describe('TicketCard', () => {
  const mockTicket: DailyPickTicket = {
    selections: [
      { home_team: 'Arsenal', away_team: 'Chelsea', bet_code: '1', odds: 2.10, edge_percent: 12.4 },
      { home_team: 'Liverpool', away_team: 'Man City', bet_code: '2', odds: 1.85, edge_percent: 9.2 },
    ],
    combined_odds: 3.89,
    stake: 10,
    potential_win: 38.90,
    confidence: 0.67,
    result: 'pending',
  };

  it('renders ticket type badge', () => {
    render(<TicketCard ticket={mockTicket} type="best" />);
    expect(screen.getByText(/BEST BET/i)).toBeInTheDocument();
  });

  it('renders all selections', () => {
    render(<TicketCard ticket={mockTicket} type="best" />);
    expect(screen.getByText(/Arsenal/)).toBeInTheDocument();
    expect(screen.getByText(/Liverpool/)).toBeInTheDocument();
  });

  it('shows combined odds', () => {
    render(<TicketCard ticket={mockTicket} type="best" />);
    expect(screen.getByText(/@3.89/)).toBeInTheDocument();
  });

  it('shows potential win', () => {
    render(<TicketCard ticket={mockTicket} type="best" />);
    expect(screen.getByText(/€38.90/)).toBeInTheDocument();
  });

  it('shows won result with green styling', () => {
    const wonTicket = { ...mockTicket, result: 'won' as const, pnl: 28.90 };
    render(<TicketCard ticket={wonTicket} type="best" />);
    expect(screen.getByText(/WON/)).toBeInTheDocument();
    expect(screen.getByText(/\+€28.90/)).toBeInTheDocument();
  });

  it('shows lost result with red styling', () => {
    const lostTicket = { ...mockTicket, result: 'lost' as const, pnl: -10 };
    render(<TicketCard ticket={lostTicket} type="best" />);
    expect(screen.getByText(/LOST/)).toBeInTheDocument();
    expect(screen.getByText(/-€10.00/)).toBeInTheDocument();
  });
});
```

**Step 2: Run test to verify it fails**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm test -- --run`
Expected: FAIL (component not found)

**Step 3: Create the component**

Create `frontend/src/components/TicketCard.tsx`:

```typescript
import React from 'react';
import { DailyPickTicket } from '../types';

interface TicketCardProps {
  ticket: DailyPickTicket;
  type: 'best' | 'alternative';
}

const TicketCard: React.FC<TicketCardProps> = ({ ticket, type }) => {
  const isBest = type === 'best';
  const icon = isBest ? '⭐' : '🔄';
  const title = isBest ? 'BEST BET' : 'ALTERNATIVE';

  const getResultBadge = () => {
    if (ticket.result === 'pending') {
      return <span className="badge bg-secondary">PENDING</span>;
    }
    if (ticket.result === 'won') {
      return (
        <span className="badge bg-success">
          WON +€{ticket.pnl?.toFixed(2)}
        </span>
      );
    }
    return (
      <span className="badge bg-danger">
        LOST -€{Math.abs(ticket.pnl || 0).toFixed(2)}
      </span>
    );
  };

  const getBetLabel = (betCode: string): string => {
    switch (betCode) {
      case '1': return 'Home Win';
      case 'X': return 'Draw';
      case '2': return 'Away Win';
      default: return betCode;
    }
  };

  return (
    <div className="card mb-3">
      <div className="card-header d-flex justify-content-between align-items-center">
        <span>
          {icon} <strong>{title}</strong>
        </span>
        {ticket.result !== 'pending' && getResultBadge()}
      </div>
      <div className="card-body">
        <div className="mb-3">
          <span className="text-muted">
            {ticket.selections.length}-fold Accumulator
          </span>
          <span className="float-end fw-bold">@{ticket.combined_odds.toFixed(2)}</span>
        </div>

        <ul className="list-unstyled mb-3">
          {ticket.selections.map((sel, idx) => (
            <li key={idx} className="d-flex justify-content-between py-1 border-bottom">
              <span>
                {sel.home_team} vs {sel.away_team}
              </span>
              <span>
                <span className="badge bg-primary me-2">{getBetLabel(sel.bet_code)}</span>
                <span className="text-muted">@{sel.odds.toFixed(2)}</span>
              </span>
            </li>
          ))}
        </ul>

        <div className="d-flex justify-content-between">
          <div>
            <small className="text-muted">Stake</small>
            <div className="fw-bold">€{ticket.stake.toFixed(2)}</div>
          </div>
          <div className="text-end">
            <small className="text-muted">Potential Win</small>
            <div className="fw-bold text-success">€{ticket.potential_win.toFixed(2)}</div>
          </div>
        </div>

        {ticket.confidence && (
          <div className="mt-2">
            <small className="text-muted">
              Model confidence: {(ticket.confidence * 100).toFixed(0)}%
            </small>
          </div>
        )}
      </div>
    </div>
  );
};

export default TicketCard;
```

**Step 4: Run tests to verify they pass**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm test -- --run`
Expected: All pass

**Step 5: Commit**

```bash
git add frontend/src/components/TicketCard.tsx frontend/src/components/__tests__/TicketCard.test.tsx
git commit -m "feat: add TicketCard component"
```

---

## Task 10: Create HomePage Component

**Files:**
- Create: `frontend/src/pages/HomePage.tsx`

**Step 1: Create the HomePage component**

Create `frontend/src/pages/HomePage.tsx`:

```typescript
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchTodaysPicks, fetchRecentPicks } from '../services/api';
import { DailyPick, RecentPicksResponse } from '../types';
import TicketCard from '../components/TicketCard';

const HomePage: React.FC = () => {
  const [todaysPick, setTodaysPick] = useState<DailyPick | null>(null);
  const [recentPicks, setRecentPicks] = useState<RecentPicksResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        const [today, recent] = await Promise.allSettled([
          fetchTodaysPicks(),
          fetchRecentPicks(7),
        ]);

        if (today.status === 'fulfilled') {
          setTodaysPick(today.value);
        }
        if (recent.status === 'fulfilled') {
          setRecentPicks(recent.value);
        }
      } catch (err) {
        setError('Failed to load data');
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const formatDate = (dateStr: string): string => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-GB', {
      weekday: 'short',
      month: 'short',
      day: 'numeric'
    });
  };

  const getResultIcon = (result: string): string => {
    if (result === 'won') return '✅';
    if (result === 'lost') return '❌';
    return '⏳';
  };

  const formatPnl = (pnl: number | undefined): string => {
    if (pnl === undefined || pnl === null) return '-';
    if (pnl >= 0) return `+€${pnl.toFixed(2)}`;
    return `-€${Math.abs(pnl).toFixed(2)}`;
  };

  if (loading) {
    return (
      <div className="container mt-4">
        <div className="text-center">
          <div className="spinner-border" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mt-4">
      {/* Stats Bar */}
      {recentPicks && (
        <div className="alert alert-light mb-4">
          <div className="d-flex justify-content-around text-center">
            <div>
              <small className="text-muted">This week</small>
              <div className={`fw-bold ${recentPicks.this_week_pnl >= 0 ? 'text-success' : 'text-danger'}`}>
                {recentPicks.this_week_pnl >= 0 ? '+' : ''}€{recentPicks.this_week_pnl.toFixed(2)}
              </div>
            </div>
            <div>
              <small className="text-muted">Profitable days</small>
              <div className="fw-bold">
                {recentPicks.days_profitable}/{recentPicks.total_days}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Today's Picks */}
      <h4 className="mb-3">
        🎯 Today's Picks
        <small className="text-muted ms-2">
          {new Date().toLocaleDateString('en-GB', {
            weekday: 'long',
            month: 'long',
            day: 'numeric',
            year: 'numeric'
          })}
        </small>
      </h4>

      {error && (
        <div className="alert alert-danger">{error}</div>
      )}

      {!todaysPick ? (
        <div className="alert alert-info">
          No picks generated yet for today. Check back after the daily analysis runs.
        </div>
      ) : (
        <div className="row">
          <div className="col-md-6">
            <TicketCard ticket={todaysPick.best_bet} type="best" />
          </div>
          <div className="col-md-6">
            <TicketCard ticket={todaysPick.alternative} type="alternative" />
          </div>
        </div>
      )}

      {/* Recent Results */}
      <div className="mt-4">
        <div className="d-flex justify-content-between align-items-center mb-3">
          <h4>📋 Recent Results</h4>
          <Link to="/track-record" className="btn btn-outline-primary btn-sm">
            View Full Track Record →
          </Link>
        </div>

        {recentPicks && recentPicks.picks.length > 0 ? (
          <div className="table-responsive">
            <table className="table table-sm">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Best Bet</th>
                  <th>Alternative</th>
                </tr>
              </thead>
              <tbody>
                {recentPicks.picks
                  .filter(p => p.date !== todaysPick?.date)
                  .slice(0, 7)
                  .map((pick) => (
                    <tr key={pick.date}>
                      <td>{formatDate(pick.date)}</td>
                      <td>
                        {getResultIcon(pick.best_bet.result)}{' '}
                        <span className={pick.best_bet.pnl && pick.best_bet.pnl >= 0 ? 'text-success' : 'text-danger'}>
                          {formatPnl(pick.best_bet.pnl)}
                        </span>
                      </td>
                      <td>
                        {getResultIcon(pick.alternative.result)}{' '}
                        <span className={pick.alternative.pnl && pick.alternative.pnl >= 0 ? 'text-success' : 'text-danger'}>
                          {formatPnl(pick.alternative.pnl)}
                        </span>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted">No recent results yet.</p>
        )}
      </div>

      {/* Footer link to Match Explorer */}
      <div className="mt-4 pt-4 border-top text-center">
        <Link to="/explorer" className="text-muted">
          🔍 Match Explorer
        </Link>
      </div>
    </div>
  );
};

export default HomePage;
```

**Step 2: Run frontend build to check for errors**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm run build`
Expected: Build succeeds

**Step 3: Commit**

```bash
git add frontend/src/pages/HomePage.tsx
git commit -m "feat: add HomePage component with today's picks and recent results"
```

---

## Task 11: Create TrackRecordPage Component

**Files:**
- Create: `frontend/src/pages/TrackRecordPage.tsx`

**Step 1: Create the TrackRecordPage component**

Create `frontend/src/pages/TrackRecordPage.tsx`:

```typescript
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchTrackRecord } from '../services/api';
import { TrackRecordResponse, TrackRecordStats } from '../types';

const TrackRecordPage: React.FC = () => {
  const [data, setData] = useState<TrackRecordResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [period, setPeriod] = useState<number | undefined>(undefined);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        const response = await fetchTrackRecord(period, 50);
        setData(response);
      } catch (err) {
        console.error('Failed to load track record:', err);
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, [period]);

  const formatDate = (dateStr: string): string => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-GB', {
      month: 'short',
      day: 'numeric'
    });
  };

  const StatCard: React.FC<{ title: string; stats: TrackRecordStats; icon: string }> = ({
    title, stats, icon
  }) => (
    <div className="card mb-3">
      <div className="card-header">
        <strong>{icon} {title}</strong>
      </div>
      <div className="card-body">
        <div className="row text-center">
          <div className="col-4">
            <div className={`h4 ${stats.total_pnl >= 0 ? 'text-success' : 'text-danger'}`}>
              {stats.total_pnl >= 0 ? '+' : ''}€{stats.total_pnl.toFixed(2)}
            </div>
            <small className="text-muted">Total P/L</small>
          </div>
          <div className="col-4">
            <div className="h4">{(stats.win_rate * 100).toFixed(0)}%</div>
            <small className="text-muted">Win Rate</small>
            <div className="small text-muted">{stats.wins}/{stats.total_picks} days</div>
          </div>
          <div className="col-4">
            <div className={`h4 ${stats.roi >= 0 ? 'text-success' : 'text-danger'}`}>
              {stats.roi >= 0 ? '+' : ''}{(stats.roi * 100).toFixed(1)}%
            </div>
            <small className="text-muted">ROI</small>
            <div className="small text-muted">on €{stats.total_staked.toFixed(0)}</div>
          </div>
        </div>
      </div>
    </div>
  );

  const getResultIcon = (result: string): string => {
    if (result === 'won') return '✅';
    if (result === 'lost') return '❌';
    return '⏳';
  };

  const formatPnl = (pnl: number | undefined): string => {
    if (pnl === undefined || pnl === null) return '-';
    if (pnl >= 0) return `+€${pnl.toFixed(2)}`;
    return `-€${Math.abs(pnl).toFixed(2)}`;
  };

  if (loading) {
    return (
      <div className="container mt-4">
        <div className="text-center">
          <div className="spinner-border" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mt-4">
      <div className="d-flex justify-content-between align-items-center mb-4">
        <div>
          <Link to="/" className="text-decoration-none">← Back</Link>
          <h3 className="mt-2 mb-0">Track Record</h3>
        </div>
        <select
          className="form-select w-auto"
          value={period || ''}
          onChange={(e) => setPeriod(e.target.value ? Number(e.target.value) : undefined)}
        >
          <option value="">All Time</option>
          <option value="7">Last 7 Days</option>
          <option value="30">Last 30 Days</option>
          <option value="90">Last 90 Days</option>
        </select>
      </div>

      {data && (
        <>
          {/* Stats Cards */}
          <div className="row">
            <div className="col-md-6">
              <StatCard title="Best Bet" stats={data.best_bet} icon="⭐" />
            </div>
            <div className="col-md-6">
              <StatCard title="Alternative" stats={data.alternative} icon="🔄" />
            </div>
          </div>

          {/* Daily History */}
          <div className="card mt-4">
            <div className="card-header">
              <strong>📅 Daily History</strong>
            </div>
            <div className="card-body p-0">
              <div className="table-responsive">
                <table className="table table-striped mb-0">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Best Bet</th>
                      <th>Odds</th>
                      <th>Alternative</th>
                      <th>Odds</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.daily_history.map((pick) => (
                      <tr key={pick.date}>
                        <td>{formatDate(pick.date)}</td>
                        <td>
                          {getResultIcon(pick.best_bet.result)}{' '}
                          <span className={
                            pick.best_bet.result === 'won' ? 'text-success' :
                            pick.best_bet.result === 'lost' ? 'text-danger' : ''
                          }>
                            {formatPnl(pick.best_bet.pnl)}
                          </span>
                        </td>
                        <td className="text-muted">@{pick.best_bet.combined_odds.toFixed(2)}</td>
                        <td>
                          {getResultIcon(pick.alternative.result)}{' '}
                          <span className={
                            pick.alternative.result === 'won' ? 'text-success' :
                            pick.alternative.result === 'lost' ? 'text-danger' : ''
                          }>
                            {formatPnl(pick.alternative.pnl)}
                          </span>
                        </td>
                        <td className="text-muted">@{pick.alternative.combined_odds.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

export default TrackRecordPage;
```

**Step 2: Run frontend build**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm run build`
Expected: Build succeeds

**Step 3: Commit**

```bash
git add frontend/src/pages/TrackRecordPage.tsx
git commit -m "feat: add TrackRecordPage with stats and history"
```

---

## Task 12: Create MatchExplorer Component

**Files:**
- Create: `frontend/src/pages/MatchExplorer.tsx`

**Step 1: Create the MatchExplorer component**

Create `frontend/src/pages/MatchExplorer.tsx`:

```typescript
import React, { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { fetchMatches, analyzeMatch } from '../services/api';
import { Match, AnalysisResult } from '../types';

const MatchExplorer: React.FC = () => {
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [sportFilter, setSportFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('upcoming');
  const [analyzing, setAnalyzing] = useState<number | null>(null);
  const [analyses, setAnalyses] = useState<Record<number, AnalysisResult>>({});

  const loadMatches = useCallback(async () => {
    try {
      setLoading(true);
      const data = await fetchMatches(
        sportFilter === 'all' ? undefined : sportFilter,
        statusFilter === 'all' ? undefined : statusFilter
      );
      setMatches(data);
    } catch (err) {
      console.error('Failed to load matches:', err);
    } finally {
      setLoading(false);
    }
  }, [sportFilter, statusFilter]);

  useEffect(() => {
    loadMatches();
  }, [loadMatches]);

  const handleAnalyze = async (matchId: number) => {
    try {
      setAnalyzing(matchId);
      const result = await analyzeMatch(matchId);
      setAnalyses(prev => ({ ...prev, [matchId]: result }));
    } catch (err) {
      console.error('Failed to analyze match:', err);
    } finally {
      setAnalyzing(null);
    }
  };

  const filteredMatches = matches.filter(match => {
    if (!searchTerm) return true;
    const term = searchTerm.toLowerCase();
    return (
      match.home_team.toLowerCase().includes(term) ||
      match.away_team.toLowerCase().includes(term) ||
      match.league?.toLowerCase().includes(term)
    );
  });

  const formatKickoff = (kickoff: string): string => {
    const date = new Date(kickoff);
    return date.toLocaleString('en-GB', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const getSportIcon = (sport?: string): string => {
    return sport === 'tennis' ? '🎾' : '⚽';
  };

  return (
    <div className="container mt-4">
      <div className="d-flex justify-content-between align-items-center mb-4">
        <div>
          <Link to="/" className="text-decoration-none">← Back</Link>
          <h3 className="mt-2 mb-0">🔍 Match Explorer</h3>
        </div>
      </div>

      {/* Filters */}
      <div className="row mb-4">
        <div className="col-md-4">
          <input
            type="text"
            className="form-control"
            placeholder="Search teams..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        <div className="col-md-4">
          <select
            className="form-select"
            value={sportFilter}
            onChange={(e) => setSportFilter(e.target.value)}
          >
            <option value="all">All Sports</option>
            <option value="football">⚽ Football</option>
            <option value="tennis">🎾 Tennis</option>
          </select>
        </div>
        <div className="col-md-4">
          <select
            className="form-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="all">All Status</option>
            <option value="upcoming">Upcoming</option>
            <option value="completed">Completed</option>
          </select>
        </div>
      </div>

      {/* Matches List */}
      {loading ? (
        <div className="text-center">
          <div className="spinner-border" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      ) : filteredMatches.length === 0 ? (
        <div className="alert alert-info">No matches found.</div>
      ) : (
        <div className="list-group">
          {filteredMatches.map((match) => {
            const analysis = analyses[match.id];
            const isAnalyzing = analyzing === match.id;

            return (
              <div key={match.id} className="list-group-item">
                <div className="d-flex justify-content-between align-items-center">
                  <div>
                    <span className="me-2">{getSportIcon(match.sport)}</span>
                    <strong>{match.home_team}</strong>
                    <span className="text-muted mx-2">vs</span>
                    <strong>{match.away_team}</strong>
                    <br />
                    <small className="text-muted">
                      {formatKickoff(match.kickoff)} • {match.league}
                    </small>
                  </div>
                  <div className="text-end">
                    {analysis ? (
                      <span className={`badge ${
                        analysis.recommendation.advice === 'BET' ? 'bg-success' :
                        analysis.recommendation.advice === 'CONSIDER' ? 'bg-warning' :
                        'bg-secondary'
                      }`}>
                        {analysis.recommendation.edge_percentage.toFixed(1)}% edge
                      </span>
                    ) : (
                      <button
                        className="btn btn-outline-primary btn-sm"
                        onClick={() => handleAnalyze(match.id)}
                        disabled={isAnalyzing}
                      >
                        {isAnalyzing ? (
                          <>
                            <span className="spinner-border spinner-border-sm me-1" />
                            Analyzing...
                          </>
                        ) : (
                          'Analyze'
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {analysis && (
                  <div className="mt-2 p-2 bg-light rounded">
                    <small>
                      <strong>Recommendation:</strong> {analysis.recommendation.recommended_bet} @ {
                        match.odds['1'] || match.odds['2']
                      } ({analysis.recommendation.advice})
                      <br />
                      <strong>Model probability:</strong> {
                        (analysis.prediction.probabilities.home_win * 100).toFixed(1)
                      }% / {
                        (analysis.prediction.probabilities.draw * 100).toFixed(1)
                      }% / {
                        (analysis.prediction.probabilities.away_win * 100).toFixed(1)
                      }%
                    </small>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default MatchExplorer;
```

**Step 2: Run frontend build**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm run build`
Expected: Build succeeds

**Step 3: Commit**

```bash
git add frontend/src/pages/MatchExplorer.tsx
git commit -m "feat: add MatchExplorer page with search and on-demand analysis"
```

---

## Task 13: Update App.tsx with New Routes

**Files:**
- Modify: `frontend/src/App.tsx`

**Step 1: Update routing and navigation**

Replace the routes section in `frontend/src/App.tsx`:

```typescript
// Update imports at top
import HomePage from './pages/HomePage';
import TrackRecordPage from './pages/TrackRecordPage';
import MatchExplorer from './pages/MatchExplorer';

// Remove old imports if present:
// import Dashboard from './pages/Dashboard';
// import ValueBets from './pages/ValueBets';
// import MatchResearch from './pages/MatchResearch';

// Update the Navbar links (find the nav element)
<nav className="navbar navbar-expand-lg navbar-dark bg-dark">
  <div className="container">
    <Link className="navbar-brand" to="/">
      Sports Betting Optimizer
    </Link>
    <div className="navbar-nav me-auto">
      <Link className="nav-link" to="/">Today</Link>
      <Link className="nav-link" to="/track-record">Track Record</Link>
    </div>
    {/* Keep UserButton and other elements */}
  </div>
</nav>

// Update Routes
<Routes>
  <Route path="/" element={<HomePage />} />
  <Route path="/track-record" element={<TrackRecordPage />} />
  <Route path="/explorer" element={<MatchExplorer />} />
</Routes>
```

**Step 2: Run frontend build and tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm run build && npm test -- --run`
Expected: All pass

**Step 3: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "feat: update App.tsx with new simplified routes"
```

---

## Task 14: Update Telegram Service for New Format

**Files:**
- Modify: `backend/app/services/telegram_service.py`

**Step 1: Add new message format functions**

Add to `backend/app/services/telegram_service.py`:

```python
async def send_daily_picks_message(
    self,
    best_bet: dict,
    alternative: dict,
    track_record: dict,
) -> bool:
    """Send daily picks in new simplified format."""

    date_str = datetime.now().strftime("%b %d")

    message = f"🎯 <b>Today's Picks — {date_str}</b>\n\n"

    # Best Bet
    message += f"⭐ <b>BEST BET</b> ({len(best_bet['selections'])}-fold @{best_bet['combined_odds']:.2f})\n"
    for sel in best_bet['selections']:
        bet_label = {'1': 'Home Win', 'X': 'Draw', '2': 'Away Win'}.get(sel['bet_code'], sel['bet_code'])
        message += f"• {sel['home_team']} vs {sel['away_team']} — {bet_label} @{sel['odds']:.2f}\n"
    message += f"Stake €{best_bet['stake']:.0f} → Win €{best_bet['potential_win']:.2f}"
    if best_bet.get('confidence'):
        message += f" | Confidence: {best_bet['confidence']*100:.0f}%"
    message += "\n\n"

    # Alternative
    message += f"🔄 <b>ALTERNATIVE</b> ({len(alternative['selections'])}-fold @{alternative['combined_odds']:.2f})\n"
    for sel in alternative['selections']:
        bet_label = {'1': 'Home Win', 'X': 'Draw', '2': 'Away Win'}.get(sel['bet_code'], sel['bet_code'])
        message += f"• {sel['home_team']} vs {sel['away_team']} — {bet_label} @{sel['odds']:.2f}\n"
    message += f"Stake €{alternative['stake']:.0f} → Win €{alternative['potential_win']:.2f}"
    if alternative.get('confidence'):
        message += f" | Confidence: {alternative['confidence']*100:.0f}%"
    message += "\n\n"

    # Track record
    best_stats = track_record.get('best_bet', {})
    message += f"Track record: {best_stats.get('win_rate', 0)*100:.0f}% win rate, "
    message += f"+€{best_stats.get('total_pnl', 0):.0f} all-time"

    return await self.send_message(message)


async def send_daily_results_message(
    self,
    pick_date: str,
    best_bet: dict,
    alternative: dict,
    week_pnl: float,
    roi: float,
) -> bool:
    """Send daily results summary in new format."""

    message = f"📊 <b>Results — {pick_date}</b>\n\n"

    # Best Bet result
    best_result = best_bet.get('result', 'pending')
    best_pnl = best_bet.get('pnl', 0)
    if best_result == 'won':
        message += f"⭐ <b>BEST BET:</b> ✅ WON +€{best_pnl:.2f}\n"
    elif best_result == 'lost':
        message += f"⭐ <b>BEST BET:</b> ❌ LOST -€{abs(best_pnl):.2f}\n"
    else:
        message += f"⭐ <b>BEST BET:</b> ⏳ Pending\n"

    for sel in best_bet.get('selections', []):
        # Would need match results here - simplified for now
        message += f"• {sel['home_team']} vs {sel['away_team']}\n"
    message += "\n"

    # Alternative result
    alt_result = alternative.get('result', 'pending')
    alt_pnl = alternative.get('pnl', 0)
    if alt_result == 'won':
        message += f"🔄 <b>ALTERNATIVE:</b> ✅ WON +€{alt_pnl:.2f}\n"
    elif alt_result == 'lost':
        message += f"🔄 <b>ALTERNATIVE:</b> ❌ LOST -€{abs(alt_pnl):.2f}\n"
    else:
        message += f"🔄 <b>ALTERNATIVE:</b> ⏳ Pending\n"

    for sel in alternative.get('selections', []):
        message += f"• {sel['home_team']} vs {sel['away_team']}\n"
    message += "\n"

    # Summary
    today_pnl = best_pnl + alt_pnl
    message += f"Today: {'+' if today_pnl >= 0 else ''}€{today_pnl:.2f} | "
    message += f"This week: {'+' if week_pnl >= 0 else ''}€{week_pnl:.2f} | "
    message += f"ROI: {roi*100:.0f}%"

    return await self.send_message(message)
```

**Step 2: Run backend tests**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest -x -q`
Expected: All pass

**Step 3: Commit**

```bash
git add backend/app/services/telegram_service.py
git commit -m "feat: add new Telegram message formats for daily picks"
```

---

## Task 15: Integration Testing

**Files:**
- Manual testing

**Step 1: Start backend server**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && uvicorn app.main:app --reload`

**Step 2: Start frontend dev server**

Run: `cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm run dev`

**Step 3: Manual verification checklist**

- [ ] Home page loads with today's picks (or "no picks" message)
- [ ] Track record page shows stats
- [ ] Match explorer loads matches with filters
- [ ] On-demand analysis works
- [ ] Navigation between pages works
- [ ] Authentication works

**Step 4: Run all tests**

Run:
```bash
cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/backend && python -m pytest
cd /Users/aneamtu/Development/personal/bets/.worktrees/ux-redesign/frontend && npm test -- --run
```
Expected: All pass

**Step 5: Final commit**

```bash
git add -A
git commit -m "feat: complete UX redesign implementation"
```

---

## Summary

**Backend changes:**
1. DailyPick model (Task 1)
2. DailyPick repository (Task 2)
3. DailyPick service (Task 3)
4. API endpoints (Task 4)
5. Job integration (Tasks 5-6)
6. Telegram updates (Task 14)

**Frontend changes:**
1. Types (Task 7)
2. API functions (Task 8)
3. TicketCard component (Task 9)
4. HomePage (Task 10)
5. TrackRecordPage (Task 11)
6. MatchExplorer (Task 12)
7. Routing updates (Task 13)

**Total: 15 tasks, ~90 steps**
