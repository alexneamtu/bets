# Code Review Improvements Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement all code review improvements to enhance betting accuracy, system reliability, and user experience.

**Architecture:** Four-phase approach - quick wins first, then algorithm improvements, quality infrastructure, and finally UX enhancements. Each phase builds on the previous, with frequent commits and verification.

**Tech Stack:** Python/FastAPI, SQLAlchemy, React/TypeScript, Recharts, tenacity (retry), pytest

---

## Phase 1: Quick Wins (System Reliability)

### Task 1: Add Missing Database Index

**Files:**
- Create: `backend/alembic/versions/20260124_add_recommendation_teams_index.py`
- Verify: `backend/app/db/models.py` (no changes needed, just verify)

**Step 1: Create migration file**

```python
"""Add index on recommendation teams for faster lookups.

Revision ID: a1b2c3d4e5f6
Revises: (previous migration)
Create Date: 2026-01-24
"""
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = None  # Will be set automatically
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "idx_recommendations_teams",
        "recommendations",
        ["home_team", "away_team"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_recommendations_teams", table_name="recommendations")
```

**Step 2: Run migration locally**

```bash
cd backend && alembic upgrade head
```

Expected: Migration applies successfully

**Step 3: Commit**

```bash
git add backend/alembic/versions/
git commit -m "feat: add index on recommendation teams for faster lookups"
```

---

### Task 2: Add Retry Logic with Exponential Backoff

**Files:**
- Create: `backend/app/utils/retry.py`
- Modify: `backend/app/adapters/sofascore_adapter.py`
- Modify: `backend/app/adapters/reddit_adapter.py`
- Modify: `backend/app/adapters/espn_adapter.py`
- Test: `backend/tests/utils/test_retry.py`

**Step 1: Write the failing test**

```python
# backend/tests/utils/test_retry.py
import pytest
from unittest.mock import AsyncMock, patch
from app.utils.retry import async_retry, RetryExhausted


@pytest.mark.asyncio
async def test_retry_succeeds_on_first_attempt():
    mock_fn = AsyncMock(return_value="success")
    result = await async_retry(mock_fn, max_attempts=3)
    assert result == "success"
    assert mock_fn.call_count == 1


@pytest.mark.asyncio
async def test_retry_succeeds_after_failures():
    mock_fn = AsyncMock(side_effect=[Exception("fail"), Exception("fail"), "success"])
    result = await async_retry(mock_fn, max_attempts=3, base_delay=0.01)
    assert result == "success"
    assert mock_fn.call_count == 3


@pytest.mark.asyncio
async def test_retry_exhausted_raises():
    mock_fn = AsyncMock(side_effect=Exception("always fails"))
    with pytest.raises(RetryExhausted):
        await async_retry(mock_fn, max_attempts=3, base_delay=0.01)
    assert mock_fn.call_count == 3
```

**Step 2: Run test to verify it fails**

```bash
cd backend && pytest tests/utils/test_retry.py -v
```

Expected: FAIL (module not found)

**Step 3: Write minimal implementation**

```python
# backend/app/utils/__init__.py
# (create empty file if not exists)
```

```python
# backend/app/utils/retry.py
"""Retry utilities with exponential backoff."""

import asyncio
import logging
import random
from typing import Any, Callable, Optional, Type, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class RetryExhausted(Exception):
    """Raised when all retry attempts are exhausted."""
    pass


async def async_retry(
    fn: Callable[..., Any],
    *args: Any,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    retryable_exceptions: tuple[Type[Exception], ...] = (Exception,),
    **kwargs: Any,
) -> T:
    """
    Retry an async function with exponential backoff.

    Args:
        fn: Async function to call
        max_attempts: Maximum number of attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential backoff
        jitter: Add random jitter to delay
        retryable_exceptions: Exceptions that trigger retry

    Returns:
        Result from successful function call

    Raises:
        RetryExhausted: When all attempts fail
    """
    last_exception: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        try:
            return await fn(*args, **kwargs)
        except retryable_exceptions as e:
            last_exception = e

            if attempt == max_attempts:
                logger.warning(
                    f"Retry exhausted after {max_attempts} attempts: {e}"
                )
                raise RetryExhausted(f"Failed after {max_attempts} attempts") from e

            # Calculate delay with exponential backoff
            delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)

            # Add jitter (±25%)
            if jitter:
                delay = delay * (0.75 + random.random() * 0.5)

            logger.info(
                f"Attempt {attempt}/{max_attempts} failed: {e}. "
                f"Retrying in {delay:.2f}s..."
            )
            await asyncio.sleep(delay)

    # Should not reach here, but just in case
    raise RetryExhausted("Unexpected retry exhaustion") from last_exception
```

**Step 4: Run test to verify it passes**

```bash
cd backend && pytest tests/utils/test_retry.py -v
```

Expected: PASS

**Step 5: Update SofaScore adapter to use retry**

Modify `backend/app/adapters/sofascore_adapter.py`:

```python
# Add import at top
from app.utils.retry import async_retry, RetryExhausted

# Replace _rate_limited_request function (around line 63-94):
async def _rate_limited_request(
    client: httpx.AsyncClient,
    url: str,
    params: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Make a rate-limited request to SofaScore API with retry."""
    global _last_request_time

    async def _do_request() -> dict[str, Any]:
        nonlocal _last_request_time

        async with _request_lock:
            if _last_request_time:
                elapsed = (datetime.now(timezone.utc) - _last_request_time).total_seconds()
                if elapsed < MIN_REQUEST_INTERVAL:
                    await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)

            response = await client.get(url, params=params)
            _last_request_time = datetime.now(timezone.utc)

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 429:
                raise Exception("Rate limited")
            else:
                raise Exception(f"HTTP {response.status_code}")

    try:
        return await async_retry(
            _do_request,
            max_attempts=3,
            base_delay=2.0,
            max_delay=30.0,
        )
    except RetryExhausted:
        logger.warning(f"Request failed after retries: {url}")
        return None
    except Exception as e:
        logger.error(f"Request error: {e}")
        return None
```

**Step 6: Commit**

```bash
git add backend/app/utils/ backend/tests/utils/ backend/app/adapters/sofascore_adapter.py
git commit -m "feat: add retry logic with exponential backoff for external APIs"
```

---

### Task 3: Extract Magic Numbers to Constants

**Files:**
- Modify: `backend/app/services/telegram_service.py`
- Modify: `backend/app/services/daily_pick_service.py`
- Modify: `backend/app/constants.py`

**Step 1: Add constants to constants.py**

```python
# Add to backend/app/constants.py

# Betting constants
DEFAULT_TICKET_STAKE_RON = 10.0
SYSTEM_BET_STAKE_PER_COMBO_RON = 5.0
RECOMMENDED_TICKET_STAKE_RON = 20.0

# Algorithm thresholds
MIN_ACCUMULATOR_PROBABILITY = 0.45
MAX_ACCUMULATOR_LEG_ODDS = 2.5
MIN_COMBINED_ODDS_TARGET = 5.0
MAX_ACCUMULATOR_LEGS = 4

# Kelly Criterion
KELLY_FRACTION = 0.25  # Use quarter-Kelly for safety
MAX_STAKE_PERCENT = 0.05  # Never stake more than 5% of bankroll
```

**Step 2: Update telegram_service.py**

Replace magic number `ticket_stake = 20` with constant import.

**Step 3: Update daily_pick_service.py**

Replace inline constants with imports from constants.py.

**Step 4: Run checks**

```bash
cd backend && black app/ tests/ && ruff check app/ --fix && mypy app/ --ignore-missing-imports
```

**Step 5: Commit**

```bash
git add backend/app/constants.py backend/app/services/
git commit -m "refactor: extract magic numbers to constants module"
```

---

## Phase 2: Algorithm Improvements

### Task 4: Implement Dixon-Coles Tau Correction

**Files:**
- Modify: `backend/app/adapters/penaltyblog_adapter.py`
- Test: `backend/tests/adapters/test_dixon_coles.py`

**Step 1: Write the failing test**

```python
# backend/tests/adapters/test_dixon_coles.py
import pytest
from app.adapters.penaltyblog_adapter import dixon_coles_tau_correction


def test_tau_correction_0_0():
    """Both teams score 0 - should reduce probability."""
    correction = dixon_coles_tau_correction(0, 0, 1.0, 1.0, rho=-0.13)
    assert 0.85 < correction < 0.90  # Should be less than 1


def test_tau_correction_0_1():
    """Home 0, Away 1 - away defense stronger than expected."""
    correction = dixon_coles_tau_correction(0, 1, 1.0, 1.0, rho=-0.13)
    assert correction > 1.0  # Should boost probability


def test_tau_correction_1_0():
    """Home 1, Away 0 - home attack stronger than expected."""
    correction = dixon_coles_tau_correction(1, 0, 1.0, 1.0, rho=-0.13)
    assert correction > 1.0  # Should boost probability


def test_tau_correction_1_1():
    """Both score 1 - slight reduction."""
    correction = dixon_coles_tau_correction(1, 1, 1.0, 1.0, rho=-0.13)
    assert correction > 1.0  # Should boost (rho is negative)


def test_tau_correction_high_scoring():
    """High scoring game (3-2) - no correction needed."""
    correction = dixon_coles_tau_correction(3, 2, 1.5, 1.2, rho=-0.13)
    assert correction == 1.0
```

**Step 2: Run test to verify it fails**

```bash
cd backend && pytest tests/adapters/test_dixon_coles.py -v
```

Expected: FAIL (function not defined)

**Step 3: Implement tau correction**

Add to `backend/app/adapters/penaltyblog_adapter.py`:

```python
def dixon_coles_tau_correction(
    home_goals: int,
    away_goals: int,
    expected_home: float,
    expected_away: float,
    rho: float = -0.13,
) -> float:
    """
    Apply Dixon-Coles correction factor for low-scoring games.

    The standard Poisson model assumes independence between home and away goals.
    Dixon-Coles (1997) introduced a correction factor (tau) for low-scoring games
    (0-0, 0-1, 1-0, 1-1) where this independence assumption is weakest.

    Args:
        home_goals: Actual or expected home goals
        away_goals: Actual or expected away goals
        expected_home: Lambda (expected) for home team
        expected_away: Lambda (expected) for away team
        rho: Correlation parameter (typically -0.13 to -0.03)

    Returns:
        Tau correction factor (multiply with Poisson probability)
    """
    if home_goals == 0 and away_goals == 0:
        # 0-0: Both defenses stronger than expected
        return 1 - expected_home * expected_away * rho
    elif home_goals == 0 and away_goals == 1:
        # 0-1: Away attack/home defense interaction
        return 1 + expected_home * rho
    elif home_goals == 1 and away_goals == 0:
        # 1-0: Home attack/away defense interaction
        return 1 + expected_away * rho
    elif home_goals == 1 and away_goals == 1:
        # 1-1: Both score exactly 1
        return 1 - rho
    else:
        # No correction for higher-scoring games
        return 1.0
```

**Step 4: Update _calculate_poisson_grid to apply tau**

```python
@lru_cache(maxsize=256)  # Increased cache size
def _calculate_poisson_grid(
    expected_home: float,
    expected_away: float,
    max_goals: int,
    apply_dixon_coles: bool = True,
) -> Tuple[float, float, float, int, int]:
    """Calculate Poisson probabilities with optional Dixon-Coles correction."""
    # ... existing code ...

    for home_goals in range(max_goals + 1):
        home_pmf = poisson.pmf(home_goals, expected_home)

        for away_goals in range(max_goals + 1):
            away_pmf = poisson.pmf(away_goals, expected_away)
            prob_score = home_pmf * away_pmf

            # Apply Dixon-Coles correction for low-scoring outcomes
            if apply_dixon_coles:
                tau = dixon_coles_tau_correction(
                    home_goals, away_goals, expected_home, expected_away
                )
                prob_score *= tau

            # ... rest of accumulation logic ...
```

**Step 5: Run tests**

```bash
cd backend && pytest tests/adapters/test_dixon_coles.py -v
```

Expected: PASS

**Step 6: Commit**

```bash
git add backend/app/adapters/penaltyblog_adapter.py backend/tests/adapters/
git commit -m "feat: implement Dixon-Coles tau correction for low-scoring games"
```

---

### Task 5: Implement Dynamic Team Rating Updates

**Files:**
- Create: `backend/app/services/rating_update_service.py`
- Modify: `backend/app/jobs/results_checker_job.py`
- Test: `backend/tests/services/test_rating_update_service.py`

**Step 1: Write the failing test**

```python
# backend/tests/services/test_rating_update_service.py
import pytest
from app.services.rating_update_service import calculate_rating_update


def test_home_win_updates_ratings():
    """Home win should boost home attack, away defense weakens."""
    home_attack, home_defense, away_attack, away_defense = calculate_rating_update(
        home_score=2,
        away_score=0,
        home_attack=1.0,
        home_defense=1.0,
        away_attack=1.0,
        away_defense=1.0,
        expected_home=1.5,
        expected_away=1.2,
    )
    assert home_attack > 1.0  # Home attack improved
    assert away_defense > 1.0  # Away defense weakened (higher = worse)


def test_draw_minimal_update():
    """Draw should have minimal rating changes."""
    home_attack, home_defense, away_attack, away_defense = calculate_rating_update(
        home_score=1,
        away_score=1,
        home_attack=1.0,
        home_defense=1.0,
        away_attack=1.0,
        away_defense=1.0,
        expected_home=1.0,
        expected_away=1.0,
    )
    # Changes should be minimal when actual matches expected
    assert 0.95 < home_attack < 1.05
    assert 0.95 < home_defense < 1.05


def test_rating_bounds():
    """Ratings should stay within reasonable bounds."""
    home_attack, home_defense, away_attack, away_defense = calculate_rating_update(
        home_score=5,
        away_score=0,
        home_attack=2.0,  # Already high
        home_defense=0.5,  # Already low
        away_attack=0.5,
        away_defense=2.0,
        expected_home=2.0,
        expected_away=0.5,
    )
    # Should not exceed bounds
    assert 0.3 <= home_attack <= 3.0
    assert 0.3 <= home_defense <= 3.0
```

**Step 2: Run test to verify it fails**

```bash
cd backend && pytest tests/services/test_rating_update_service.py -v
```

**Step 3: Implement rating update service**

```python
# backend/app/services/rating_update_service.py
"""Service for dynamically updating team ratings based on match results."""

import logging
from typing import Tuple

logger = logging.getLogger(__name__)

# Learning rate for rating updates (lower = more stable)
LEARNING_RATE = 0.1
MIN_RATING = 0.3
MAX_RATING = 3.0


def calculate_rating_update(
    home_score: int,
    away_score: int,
    home_attack: float,
    home_defense: float,
    away_attack: float,
    away_defense: float,
    expected_home: float,
    expected_away: float,
) -> Tuple[float, float, float, float]:
    """
    Calculate updated ratings based on match result vs expectation.

    Uses a simplified ELO-like approach:
    - If team scores more than expected: boost attack rating
    - If team concedes less than expected: boost defense rating (lower = better)

    Args:
        home_score: Actual home goals
        away_score: Actual away goals
        home_attack: Current home attack rating
        home_defense: Current home defense rating
        away_attack: Current away attack rating
        away_defense: Current away defense rating
        expected_home: Expected home goals from model
        expected_away: Expected away goals from model

    Returns:
        Tuple of (new_home_attack, new_home_defense, new_away_attack, new_away_defense)
    """
    # Calculate surprises (actual - expected)
    home_attack_surprise = home_score - expected_home
    away_attack_surprise = away_score - expected_away

    # Update attack ratings (positive surprise = boost)
    new_home_attack = home_attack + LEARNING_RATE * home_attack_surprise * 0.1
    new_away_attack = away_attack + LEARNING_RATE * away_attack_surprise * 0.1

    # Update defense ratings (conceding less = better defense = lower rating)
    # If away scored less than expected, home defense improved
    new_home_defense = home_defense - LEARNING_RATE * (expected_away - away_score) * 0.1
    new_away_defense = away_defense - LEARNING_RATE * (expected_home - home_score) * 0.1

    # Clamp to bounds
    new_home_attack = max(MIN_RATING, min(MAX_RATING, new_home_attack))
    new_home_defense = max(MIN_RATING, min(MAX_RATING, new_home_defense))
    new_away_attack = max(MIN_RATING, min(MAX_RATING, new_away_attack))
    new_away_defense = max(MIN_RATING, min(MAX_RATING, new_away_defense))

    logger.debug(
        f"Rating update: home_attack {home_attack:.3f}->{new_home_attack:.3f}, "
        f"away_attack {away_attack:.3f}->{new_away_attack:.3f}"
    )

    return new_home_attack, new_home_defense, new_away_attack, new_away_defense


async def update_ratings_from_result(
    home_team: str,
    away_team: str,
    home_score: int,
    away_score: int,
) -> None:
    """
    Update team ratings in database based on match result.

    This should be called after each match result is recorded.
    """
    from app.adapters.penaltyblog_adapter import (
        get_team_strength,
        calculate_expected_goals,
    )
    from app.services.team_ratings_service import save_team_rating

    # Get current ratings
    home_strength = get_team_strength(home_team)
    away_strength = get_team_strength(away_team)

    # Calculate what we expected
    expected_home, expected_away = calculate_expected_goals(home_team, away_team)

    # Calculate new ratings
    new_home_attack, new_home_defense, new_away_attack, new_away_defense = calculate_rating_update(
        home_score=home_score,
        away_score=away_score,
        home_attack=home_strength["attack"],
        home_defense=home_strength["defense"],
        away_attack=away_strength["attack"],
        away_defense=away_strength["defense"],
        expected_home=expected_home,
        expected_away=expected_away,
    )

    # Save updated ratings
    await save_team_rating(home_team, new_home_attack, new_home_defense)
    await save_team_rating(away_team, new_away_attack, new_away_defense)

    logger.info(f"Updated ratings for {home_team} and {away_team} after {home_score}-{away_score}")
```

**Step 4: Run tests**

```bash
cd backend && pytest tests/services/test_rating_update_service.py -v
```

**Step 5: Commit**

```bash
git add backend/app/services/rating_update_service.py backend/tests/services/
git commit -m "feat: implement dynamic team rating updates based on match results"
```

---

### Task 6: Implement Kelly Criterion for Stake Sizing

**Files:**
- Modify: `backend/app/services/daily_pick_service.py`
- Test: `backend/tests/services/test_kelly_criterion.py`

**Step 1: Write the failing test**

```python
# backend/tests/services/test_kelly_criterion.py
import pytest
from app.services.daily_pick_service import calculate_kelly_stake


def test_kelly_positive_ev():
    """Positive EV should return positive stake."""
    stake = calculate_kelly_stake(
        probability=0.60,
        odds=2.0,
        bankroll=1000.0,
        kelly_fraction=0.25,
    )
    assert stake > 0
    assert stake <= 50  # Max 5% of bankroll


def test_kelly_negative_ev():
    """Negative EV should return 0 stake."""
    stake = calculate_kelly_stake(
        probability=0.30,
        odds=2.0,  # Implied prob = 50%, model says 30%
        bankroll=1000.0,
        kelly_fraction=0.25,
    )
    assert stake == 0


def test_kelly_respects_max():
    """Kelly should never exceed max stake percentage."""
    stake = calculate_kelly_stake(
        probability=0.90,  # Very confident
        odds=2.0,
        bankroll=1000.0,
        kelly_fraction=1.0,  # Full Kelly
        max_stake_percent=0.05,
    )
    assert stake <= 50  # 5% of 1000


def test_kelly_fractional():
    """Quarter Kelly should be 1/4 of full Kelly."""
    full_kelly = calculate_kelly_stake(
        probability=0.60,
        odds=2.0,
        bankroll=1000.0,
        kelly_fraction=1.0,
    )
    quarter_kelly = calculate_kelly_stake(
        probability=0.60,
        odds=2.0,
        bankroll=1000.0,
        kelly_fraction=0.25,
    )
    assert abs(quarter_kelly - full_kelly * 0.25) < 0.01
```

**Step 2: Run test to verify it fails**

**Step 3: Implement Kelly criterion**

Add to `backend/app/services/daily_pick_service.py`:

```python
def calculate_kelly_stake(
    probability: float,
    odds: float,
    bankroll: float,
    kelly_fraction: float = 0.25,
    max_stake_percent: float = 0.05,
) -> float:
    """
    Calculate optimal stake using Kelly Criterion.

    Kelly formula: f* = (bp - q) / b
    where:
        b = odds - 1 (net odds)
        p = probability of winning
        q = 1 - p (probability of losing)

    Args:
        probability: Model's estimated probability of winning
        odds: Decimal odds offered
        bankroll: Current bankroll
        kelly_fraction: Fraction of Kelly to use (0.25 = quarter Kelly)
        max_stake_percent: Maximum stake as percentage of bankroll

    Returns:
        Recommended stake amount
    """
    if probability <= 0 or probability >= 1 or odds <= 1:
        return 0.0

    b = odds - 1  # Net odds (profit per unit staked)
    p = probability
    q = 1 - p

    # Kelly fraction
    kelly_f = (b * p - q) / b

    # If negative EV, don't bet
    if kelly_f <= 0:
        return 0.0

    # Apply fractional Kelly
    stake_fraction = kelly_f * kelly_fraction

    # Apply maximum stake cap
    stake_fraction = min(stake_fraction, max_stake_percent)

    # Calculate actual stake
    stake = bankroll * stake_fraction

    return round(stake, 2)
```

**Step 4: Run tests**

**Step 5: Commit**

```bash
git add backend/app/services/daily_pick_service.py backend/tests/services/test_kelly_criterion.py
git commit -m "feat: implement Kelly Criterion for optimal stake sizing"
```

---

## Phase 3: Quality Infrastructure

### Task 7: Add Tests for value_filter_service

**Files:**
- Create: `backend/tests/services/test_value_filter_service.py`

**Step 1: Write comprehensive tests**

```python
# backend/tests/services/test_value_filter_service.py
import pytest
from unittest.mock import patch, MagicMock
from app.services.value_filter_service import (
    find_value_bets,
    find_value_candidates,
    calculate_implied_probability,
    calculate_edge,
    extract_research_summary,
)


class TestCalculations:
    def test_implied_probability(self):
        assert calculate_implied_probability(2.0) == 0.5
        assert calculate_implied_probability(4.0) == 0.25
        assert abs(calculate_implied_probability(1.5) - 0.6667) < 0.01

    def test_calculate_edge(self):
        assert calculate_edge(0.6, 0.5) == 0.1
        assert calculate_edge(0.5, 0.6) == -0.1


class TestFindValueCandidates:
    @patch("app.services.value_filter_service.predict_match_dixon_coles")
    def test_filters_by_edge(self, mock_predict):
        mock_predict.return_value = {
            "probabilities": {"home_win": 0.5, "draw": 0.3, "away_win": 0.2}
        }

        matches = [
            {"home_team": "Team A", "away_team": "Team B",
             "home_win_odds": 1.8, "draw_odds": 3.5, "away_win_odds": 5.0},
        ]

        candidates = find_value_candidates(matches, min_edge=0.05)
        # Model says 50% but odds imply 1/1.8 = 55.5% - negative edge
        assert len(candidates) == 0

    @patch("app.services.value_filter_service.predict_match_dixon_coles")
    def test_returns_positive_edge(self, mock_predict):
        mock_predict.return_value = {
            "probabilities": {"home_win": 0.6, "draw": 0.25, "away_win": 0.15}
        }

        matches = [
            {"home_team": "Team A", "away_team": "Team B",
             "home_win_odds": 2.0, "draw_odds": 3.5, "away_win_odds": 6.0},
        ]

        candidates = find_value_candidates(matches, min_edge=0.05)
        # Model says 60%, odds imply 50% - 10% edge
        assert len(candidates) == 1


class TestExtractResearchSummary:
    def test_empty_research(self):
        summary = extract_research_summary(None, "Home", "Away")
        assert summary.tipster_prediction is None
        assert summary.tipster_count == 0
        assert summary.negative_news_home == 0

    def test_extracts_tipster_consensus(self):
        research = MagicMock()
        research.tipster_predictions = [
            MagicMock(prediction="Home Win", confidence="high"),
            MagicMock(prediction="Home Win", confidence="medium"),
            MagicMock(prediction="Away Win", confidence="low"),
        ]
        research.news_items = []

        summary = extract_research_summary(research, "Team A", "Team B")
        assert summary.tipster_prediction == "Home"
        assert summary.tipster_count == 3
        assert summary.tipster_confidence == "high"
```

**Step 2: Run tests**

```bash
cd backend && pytest tests/services/test_value_filter_service.py -v
```

**Step 3: Commit**

```bash
git add backend/tests/services/test_value_filter_service.py
git commit -m "test: add comprehensive tests for value_filter_service"
```

---

### Task 8: Create Backtesting Infrastructure

**Files:**
- Create: `backend/app/services/backtest_service.py`
- Create: `backend/scripts/run_backtest.py`
- Test: `backend/tests/services/test_backtest_service.py`

**Step 1: Write failing test**

```python
# backend/tests/services/test_backtest_service.py
import pytest
from datetime import date
from app.services.backtest_service import BacktestResult, run_backtest


def test_backtest_calculates_roi():
    historical_picks = [
        {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
        {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
    ]

    result = run_backtest(historical_picks)

    assert result.total_bets == 2
    assert result.wins == 1
    assert result.losses == 1
    assert result.total_staked == 20
    assert result.total_returned == 20  # Won 1 @ 2.0 = 20, lost 1 = 0
    assert result.roi == 0.0  # Break even


def test_backtest_win_rate():
    historical_picks = [
        {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
        {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
        {"date": "2026-01-03", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
    ]

    result = run_backtest(historical_picks)

    assert result.win_rate == pytest.approx(0.6667, rel=0.01)
```

**Step 2: Implement backtest service**

```python
# backend/app/services/backtest_service.py
"""Backtesting service for validating betting strategies."""

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    """Results from a backtest run."""

    start_date: date
    end_date: date
    total_bets: int
    wins: int
    losses: int
    pushes: int
    total_staked: float
    total_returned: float
    profit: float
    roi: float
    win_rate: float
    avg_odds: float

    def __str__(self) -> str:
        return (
            f"Backtest Results ({self.start_date} to {self.end_date}):\n"
            f"  Bets: {self.total_bets} ({self.wins}W-{self.losses}L-{self.pushes}P)\n"
            f"  Win Rate: {self.win_rate:.1%}\n"
            f"  ROI: {self.roi:.1%}\n"
            f"  Profit: {self.profit:.2f}\n"
        )


def run_backtest(
    historical_picks: list[dict[str, Any]],
    initial_bankroll: float = 1000.0,
) -> BacktestResult:
    """
    Run backtest on historical picks.

    Args:
        historical_picks: List of picks with date, odds, stake, result
        initial_bankroll: Starting bankroll for simulation

    Returns:
        BacktestResult with performance metrics
    """
    if not historical_picks:
        return BacktestResult(
            start_date=date.today(),
            end_date=date.today(),
            total_bets=0, wins=0, losses=0, pushes=0,
            total_staked=0, total_returned=0, profit=0,
            roi=0, win_rate=0, avg_odds=0,
        )

    wins = 0
    losses = 0
    pushes = 0
    total_staked = 0.0
    total_returned = 0.0
    total_odds = 0.0

    for pick in historical_picks:
        stake = pick.get("stake", 10.0)
        odds = pick.get("odds", 1.0)
        result = pick.get("result", "pending")

        total_staked += stake
        total_odds += odds

        if result == "won":
            wins += 1
            total_returned += stake * odds
        elif result == "lost":
            losses += 1
            total_returned += 0
        else:  # push/void
            pushes += 1
            total_returned += stake  # Return stake on push

    total_bets = wins + losses + pushes
    profit = total_returned - total_staked
    roi = profit / total_staked if total_staked > 0 else 0
    win_rate = wins / (wins + losses) if (wins + losses) > 0 else 0
    avg_odds = total_odds / total_bets if total_bets > 0 else 0

    # Parse dates
    dates = [pick.get("date") for pick in historical_picks if pick.get("date")]
    start_date = min(dates) if dates else date.today()
    end_date = max(dates) if dates else date.today()

    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)
    if isinstance(end_date, str):
        end_date = date.fromisoformat(end_date)

    return BacktestResult(
        start_date=start_date,
        end_date=end_date,
        total_bets=total_bets,
        wins=wins,
        losses=losses,
        pushes=pushes,
        total_staked=total_staked,
        total_returned=total_returned,
        profit=profit,
        roi=roi,
        win_rate=win_rate,
        avg_odds=avg_odds,
    )
```

**Step 3: Run tests**

**Step 4: Commit**

```bash
git add backend/app/services/backtest_service.py backend/tests/services/test_backtest_service.py
git commit -m "feat: add backtesting infrastructure for strategy validation"
```

---

## Phase 4: UX Improvements

### Task 9: Add Live Polling to Frontend

**Files:**
- Modify: `frontend/src/pages/HomePage.tsx`
- Modify: `frontend/src/hooks/usePolling.ts` (create)

**Step 1: Create polling hook**

```typescript
// frontend/src/hooks/usePolling.ts
import { useEffect, useRef, useCallback } from 'react';

export function usePolling(
  callback: () => Promise<void>,
  intervalMs: number,
  enabled: boolean = true
) {
  const savedCallback = useRef(callback);

  useEffect(() => {
    savedCallback.current = callback;
  }, [callback]);

  useEffect(() => {
    if (!enabled) return;

    const tick = () => savedCallback.current();

    // Initial fetch
    tick();

    // Set up interval
    const id = setInterval(tick, intervalMs);

    return () => clearInterval(id);
  }, [intervalMs, enabled]);
}
```

**Step 2: Update HomePage to use polling**

```typescript
// Add to HomePage.tsx imports
import { usePolling } from '../hooks/usePolling';

// Add state for polling control
const [pollingEnabled, setPollingEnabled] = useState(true);

// Replace useEffect with usePolling
usePolling(loadData, 60000, pollingEnabled); // Poll every 60 seconds

// Add toggle in UI
<button
  className="btn btn-outline-secondary btn-sm"
  onClick={() => setPollingEnabled(!pollingEnabled)}
>
  {pollingEnabled ? '⏸ Pause Updates' : '▶ Resume Updates'}
</button>
```

**Step 3: Commit**

```bash
git add frontend/src/hooks/ frontend/src/pages/HomePage.tsx
git commit -m "feat: add live polling for automatic updates every 60 seconds"
```

---

### Task 10: Add Performance Dashboard with Charts

**Files:**
- Install: `npm install recharts` (in frontend)
- Create: `frontend/src/components/PerformanceChart.tsx`
- Modify: `frontend/src/pages/TrackRecordPage.tsx`

**Step 1: Install Recharts**

```bash
cd frontend && npm install recharts
```

**Step 2: Create PerformanceChart component**

```typescript
// frontend/src/components/PerformanceChart.tsx
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';

interface PerformanceData {
  date: string;
  cumulativePnl: number;
  bestBetPnl: number;
  altPnl: number;
}

interface Props {
  data: PerformanceData[];
}

export function PerformanceChart({ data }: Props) {
  return (
    <div className="card mb-4">
      <div className="card-header">
        <h5 className="mb-0">Cumulative P/L Over Time</h5>
      </div>
      <div className="card-body">
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="date" />
            <YAxis />
            <Tooltip
              formatter={(value: number) => [`${value.toFixed(2)} RON`, '']}
            />
            <Legend />
            <Line
              type="monotone"
              dataKey="cumulativePnl"
              stroke="#0d6efd"
              strokeWidth={2}
              name="Total P/L"
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="bestBetPnl"
              stroke="#198754"
              strokeWidth={1}
              name="Best Bet"
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="altPnl"
              stroke="#6c757d"
              strokeWidth={1}
              name="Alternative"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
```

**Step 3: Add chart to TrackRecordPage**

**Step 4: Commit**

```bash
git add frontend/
git commit -m "feat: add performance chart with cumulative P/L visualization"
```

---

## Final Steps

### Task 11: Run All Checks and Final Commit

**Step 1: Run all backend checks**

```bash
cd backend && black app/ tests/ && ruff check app/ --fix && ruff format app/ && mypy app/ --ignore-missing-imports
```

**Step 2: Run all tests**

```bash
cd backend && pytest tests/ -v
```

**Step 3: Run frontend checks**

```bash
cd frontend && npm run lint && npm run build
```

**Step 4: Final commit**

```bash
git add -A
git commit -m "chore: final cleanup and verification"
git push origin main
```

---

## Summary of Changes

| Phase | Task | Files Changed | Effort |
|-------|------|---------------|--------|
| 1 | DB Index | 1 migration | 5 min |
| 1 | Retry Logic | 3 files | 1 hour |
| 1 | Constants | 3 files | 30 min |
| 2 | Dixon-Coles Tau | 1 adapter + tests | 2 hours |
| 2 | Dynamic Ratings | 1 service + tests | 2 hours |
| 2 | Kelly Criterion | 1 service + tests | 1 hour |
| 3 | Value Filter Tests | 1 test file | 1 hour |
| 3 | Backtesting | 1 service + tests | 2 hours |
| 4 | Live Polling | 2 files | 30 min |
| 4 | Performance Chart | 2 files | 1 hour |

**Total Estimated Effort:** ~12 hours

---

Plan complete and saved to `docs/plans/2026-01-24-code-review-improvements.md`.

**Two execution options:**

1. **Subagent-Driven (this session)** - I dispatch fresh subagent per task, review between tasks, fast iteration

2. **Parallel Session (separate)** - Open new session with executing-plans, batch execution with checkpoints

Which approach?
