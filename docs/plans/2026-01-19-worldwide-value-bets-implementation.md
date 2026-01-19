# Worldwide Value Bets Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Expand betting optimizer to scrape all Superbet football, filter for value bets using Dixon-Coles, and deliver daily Telegram notifications with results tracking.

**Architecture:** Scheduled jobs scrape Superbet daily, calculate edges with Dixon-Coles, filter top 10 matches (>=10% edge), enhance with LLM news, send to Telegram. Results checker runs at midnight, updates outcomes, sends summary.

**Tech Stack:** FastAPI, APScheduler, python-telegram-bot, SQLAlchemy, React, DeepSeek LLM

---

## Task 1: Add Telegram and Scheduler Dependencies

**Files:**
- Modify: `backend/pyproject.toml`
- Modify: `backend/app/config.py`
- Modify: `backend/.env.example`
- Modify: `backend/.env`

**Step 1: Create pyproject.toml with dependencies**

The project doesn't have a proper pyproject.toml with dependencies. Create one:

```toml
[project]
name = "bets-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.109.0",
    "uvicorn>=0.27.0",
    "pydantic>=2.5.0",
    "pydantic-settings>=2.1.0",
    "sqlalchemy>=2.0.0",
    "httpx>=0.26.0",
    "beautifulsoup4>=4.12.0",
    "playwright>=1.41.0",
    "cachetools>=5.3.0",
    "anthropic>=0.18.0",
    "openai>=1.10.0",
    "apscheduler>=3.10.0",
    "python-telegram-bot>=21.0",
    "pytz>=2024.1",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=4.1.0",
    "respx>=0.20.0",
    "black>=24.1.0",
    "ruff>=0.1.0",
    "mypy>=1.8.0",
]

[tool.black]
line-length = 100
target-version = ['py312']
include = '\.pyi?$'

[tool.ruff]
line-length = 100
select = ["E", "F", "I", "N", "W"]
ignore = ["E501"]

[tool.ruff.per-file-ignores]
"__init__.py" = ["F401"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

**Step 2: Install new dependencies**

```bash
cd backend && source venv/bin/activate
pip install apscheduler python-telegram-bot pytz
```

**Step 3: Add config settings**

Add to `backend/app/config.py` in Settings class:

```python
    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Scheduler
    scheduler_timezone: str = "Europe/Bucharest"
    daily_scrape_hour: int = 9
    daily_scrape_minute: int = 0
    results_check_hour: int = 0
    results_check_minute: int = 0

    # Value Betting
    min_edge_threshold: float = 0.10  # 10%
    max_value_bets: int = 10
    daily_budget_ron: float = 50.0
```

**Step 4: Update .env.example**

Add:

```
# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here

# Scheduler
SCHEDULER_TIMEZONE=Europe/Bucharest
DAILY_SCRAPE_HOUR=9
DAILY_SCRAPE_MINUTE=0
RESULTS_CHECK_HOUR=0
RESULTS_CHECK_MINUTE=0

# Value Betting
MIN_EDGE_THRESHOLD=0.10
MAX_VALUE_BETS=10
DAILY_BUDGET_RON=50.0
```

**Step 5: Update .env with real values**

```
TELEGRAM_BOT_TOKEN=8437932177:AAHekvXT5PReNoFWTF-ZYBnmNmhuxmAs_DM
TELEGRAM_CHAT_ID=-1003545336095
```

**Step 6: Verify config loads**

```bash
python -c "from app.config import settings; print(settings.telegram_bot_token[:10])"
```

**Step 7: Commit**

```bash
git add backend/pyproject.toml backend/app/config.py backend/.env.example
git commit -m "feat: add Telegram and scheduler configuration"
```

---

## Task 2: Add Recommendation Database Model

**Files:**
- Modify: `backend/app/db/models.py`
- Create: `backend/app/repositories/recommendation_repository.py`

**Step 1: Add Recommendation model to db/models.py**

Add after ScrapeJob class:

```python
class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(DateTime)  # The day this recommendation is for
    home_team: Mapped[str] = mapped_column(String(100))
    away_team: Mapped[str] = mapped_column(String(100))
    league: Mapped[str] = mapped_column(String(100))
    kickoff: Mapped[datetime] = mapped_column(DateTime)
    best_bet: Mapped[str] = mapped_column(String(20))  # "Home", "Draw", "Away"
    odds: Mapped[float] = mapped_column(Numeric(5, 2))
    edge_percent: Mapped[float] = mapped_column(Numeric(5, 2))
    model_probability: Mapped[float] = mapped_column(Numeric(5, 4))
    implied_probability: Mapped[float] = mapped_column(Numeric(5, 4))
    stake_ron: Mapped[float] = mapped_column(Numeric(6, 2))
    news_summary: Mapped[Optional[str]] = mapped_column(Text)
    key_factors: Mapped[Optional[str]] = mapped_column(Text)  # JSON array as string

    # Results (filled after match)
    home_score: Mapped[Optional[int]] = mapped_column(Integer)
    away_score: Mapped[Optional[int]] = mapped_column(Integer)
    outcome: Mapped[Optional[str]] = mapped_column(String(20))  # "won", "lost", "void"
    profit_ron: Mapped[Optional[float]] = mapped_column(Numeric(8, 2))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    result_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    __table_args__ = (
        Index("idx_recommendations_date", "date"),
        Index("idx_recommendations_outcome", "outcome"),
    )
```

**Step 2: Create recommendation repository**

Create `backend/app/repositories/recommendation_repository.py`:

```python
"""Repository for managing betting recommendations."""

import json
import logging
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Recommendation

logger = logging.getLogger(__name__)


async def save_recommendation(
    session: AsyncSession,
    recommendation_data: dict,
) -> Recommendation:
    """Save a new recommendation to the database."""
    # Convert key_factors list to JSON string
    key_factors = recommendation_data.get("key_factors", [])
    if isinstance(key_factors, list):
        key_factors = json.dumps(key_factors)

    rec = Recommendation(
        date=recommendation_data["date"],
        home_team=recommendation_data["home_team"],
        away_team=recommendation_data["away_team"],
        league=recommendation_data["league"],
        kickoff=recommendation_data["kickoff"],
        best_bet=recommendation_data["best_bet"],
        odds=recommendation_data["odds"],
        edge_percent=recommendation_data["edge_percent"],
        model_probability=recommendation_data["model_probability"],
        implied_probability=recommendation_data["implied_probability"],
        stake_ron=recommendation_data["stake_ron"],
        news_summary=recommendation_data.get("news_summary"),
        key_factors=key_factors,
    )
    session.add(rec)
    await session.commit()
    await session.refresh(rec)
    return rec


async def get_recommendations_for_date(
    session: AsyncSession,
    target_date: date,
) -> list[Recommendation]:
    """Get all recommendations for a specific date."""
    stmt = select(Recommendation).where(
        Recommendation.date >= datetime.combine(target_date, datetime.min.time()),
        Recommendation.date < datetime.combine(target_date, datetime.max.time()),
    ).order_by(Recommendation.edge_percent.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_pending_results(session: AsyncSession) -> list[Recommendation]:
    """Get recommendations where outcome is not yet set and kickoff has passed."""
    now = datetime.now(timezone.utc)
    stmt = select(Recommendation).where(
        Recommendation.outcome.is_(None),
        Recommendation.kickoff < now,
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_recommendation_result(
    session: AsyncSession,
    rec_id: int,
    home_score: int,
    away_score: int,
    outcome: str,
    profit_ron: float,
) -> None:
    """Update recommendation with match result."""
    stmt = select(Recommendation).where(Recommendation.id == rec_id)
    result = await session.execute(stmt)
    rec = result.scalar_one_or_none()
    if rec:
        rec.home_score = home_score
        rec.away_score = away_score
        rec.outcome = outcome
        rec.profit_ron = profit_ron
        rec.result_checked_at = datetime.now(timezone.utc)
        await session.commit()


async def get_profit_summary(
    session: AsyncSession,
    start_date: Optional[date] = None,
) -> dict:
    """Get profit/loss summary."""
    stmt = select(Recommendation).where(Recommendation.outcome.isnot(None))
    if start_date:
        stmt = stmt.where(Recommendation.date >= datetime.combine(start_date, datetime.min.time()))
    result = await session.execute(stmt)
    recs = list(result.scalars().all())

    total_profit = sum(r.profit_ron or 0 for r in recs)
    won = sum(1 for r in recs if r.outcome == "won")
    lost = sum(1 for r in recs if r.outcome == "lost")

    return {
        "total_profit_ron": total_profit,
        "won": won,
        "lost": lost,
        "total": len(recs),
        "win_rate": won / len(recs) if recs else 0,
    }
```

**Step 3: Commit**

```bash
git add backend/app/db/models.py backend/app/repositories/recommendation_repository.py
git commit -m "feat: add Recommendation model and repository"
```

---

## Task 3: Expand Superbet Scraper for All Football

**Files:**
- Modify: `backend/app/scrapers/superbet_scraper.py`

**Step 1: Update scraper URL and add league extraction**

Replace the `SuperbetScraper` class with expanded version:

```python
"""Superbet.ro odds scraper using Playwright"""

import asyncio
import logging
from functools import wraps
from typing import Any, Callable, TypeVar, cast

from bs4 import BeautifulSoup
from playwright.async_api import Browser, Page, Playwright, async_playwright

from app.config import settings
from app.scrapers.browser_config import (
    configure_page_stealth,
    create_stealth_context,
    get_browser_launch_options,
)
from app.scrapers.exceptions import (
    ScrapingBlockedException,
    ScrapingParseException,
    ScrapingTimeoutException,
)

F = TypeVar("F", bound=Callable[..., Any])

logger = logging.getLogger(__name__)


def retry_on_timeout(max_retries: int = 2, delay: float = 5.0) -> Callable[[F], F]:
    """Decorator to retry function on TimeoutError"""

    def decorator(func: F) -> F:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except TimeoutError as e:
                    last_exception = e
                    if attempt < max_retries:
                        wait_time = delay * (2**attempt)
                        logger.warning(
                            f"Attempt {attempt + 1} timed out, retrying in {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(f"All {max_retries + 1} attempts failed")
            raise ScrapingTimeoutException(
                f"Failed after {max_retries + 1} attempts: {last_exception}"
            )

        return cast(F, wrapper)

    return decorator


class SuperbetScraper:
    """Scrapes 1X2 odds from Superbet.ro - all football matches"""

    # Main football page with all leagues
    SUPERBET_URL = "https://www.superbet.ro/sport/fotbal"
    LIGA1_URL = "https://www.superbet.ro/sport/fotbal/romania/liga-1"
    TIMEOUT_MS = settings.scraping_timeout * 1000

    async def scrape_all_football(self) -> list[dict[str, Any]]:
        """Scrape all football matches with 1X2 odds"""
        async with async_playwright() as p:
            browser = await self._launch_browser(p)
            try:
                matches = await self._scrape_with_browser(browser, self.SUPERBET_URL)
                return matches
            finally:
                await browser.close()

    async def scrape_liga1_matches(self) -> list[dict[str, Any]]:
        """Scrape Liga 1 matches only (backward compatibility)"""
        async with async_playwright() as p:
            browser = await self._launch_browser(p)
            try:
                matches = await self._scrape_with_browser(browser, self.LIGA1_URL)
                return matches
            finally:
                await browser.close()

    async def _launch_browser(self, playwright: Playwright) -> Browser:
        """Launch browser with configuration"""
        options = get_browser_launch_options()
        return await playwright.chromium.launch(**options)

    async def _scrape_with_browser(
        self, browser: Browser, url: str
    ) -> list[dict[str, Any]]:
        """Scrape matches using browser instance"""
        context = await create_stealth_context(browser)
        page = await context.new_page()
        await configure_page_stealth(page)
        try:
            matches = await self._navigate_and_scrape(page, url)
            return matches
        finally:
            await page.close()
            await context.close()

    @retry_on_timeout(max_retries=settings.scraping_max_retries)
    async def _navigate_and_scrape(
        self, page: Page, url: str
    ) -> list[dict[str, Any]]:
        """Navigate to Superbet and scrape matches"""
        try:
            response = await page.goto(
                url, wait_until="networkidle", timeout=self.TIMEOUT_MS
            )

            if response is None or response.status != 200:
                raise ScrapingBlockedException(
                    f"Failed to load page: status={response.status if response else 'None'}"
                )

            content = await page.content()
            if "captcha" in content.lower() or "blocked" in content.lower():
                raise ScrapingBlockedException("Captcha or block page detected")

            # Scroll to load more matches (lazy loading)
            await self._scroll_to_load_all(page)

            try:
                await page.wait_for_selector(".match-row", timeout=10000, state="visible")
            except Exception:
                logger.warning("No match rows found on page")
                return []

            match_rows = await page.query_selector_all(".match-row")
            if not match_rows:
                return []

            matches = []
            current_league = "Unknown"

            # Parse page content for league headers
            page_content = await page.content()
            soup = BeautifulSoup(page_content, "html.parser")

            for row in match_rows:
                try:
                    row_html = await row.inner_html()
                    match_data = self._parse_match_row(
                        f"<div class='match-row'>{row_html}</div>"
                    )
                    # Try to get league from context
                    match_data["league"] = await self._get_league_for_row(row, page)
                    matches.append(match_data)
                except ScrapingParseException as e:
                    logger.warning(f"Skipping invalid match row: {e}")
                    continue

            logger.info(f"Successfully scraped {len(matches)} matches")
            return matches

        except TimeoutError as e:
            raise ScrapingTimeoutException(f"Navigation timed out: {e}")
        except Exception as e:
            if isinstance(
                e,
                (ScrapingBlockedException, ScrapingParseException, ScrapingTimeoutException),
            ):
                raise
            logger.error(f"Unexpected scraping error: {e}")
            raise ScrapingParseException(f"Scraping failed: {e}")

    async def _scroll_to_load_all(self, page: Page) -> None:
        """Scroll page to trigger lazy loading of all matches"""
        for _ in range(5):  # Scroll 5 times
            await page.evaluate("window.scrollBy(0, 1000)")
            await asyncio.sleep(0.5)
        # Scroll back to top
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(0.5)

    async def _get_league_for_row(self, row: Any, page: Page) -> str:
        """Try to extract league name for a match row"""
        try:
            # Look for league header above the match row
            league_elem = await row.evaluate(
                """(el) => {
                    let prev = el.previousElementSibling;
                    while (prev) {
                        if (prev.classList.contains('league-header') ||
                            prev.classList.contains('competition-name')) {
                            return prev.textContent;
                        }
                        prev = prev.previousElementSibling;
                    }
                    return null;
                }"""
            )
            if league_elem:
                return league_elem.strip()
        except Exception:
            pass
        return "Unknown"

    def _parse_match_row(self, row_html: str) -> dict[str, Any]:
        """Parse a single match row from HTML"""
        try:
            soup = BeautifulSoup(row_html, "html.parser")

            home_elem = soup.find("div", class_="team-home")
            away_elem = soup.find("div", class_="team-away")
            if not home_elem or not away_elem:
                raise ScrapingParseException("Team elements not found")

            home_team = home_elem.get_text(strip=True)
            away_team = away_elem.get_text(strip=True)

            odds_container = soup.find("div", class_="odds")
            if not odds_container:
                raise ScrapingParseException("Odds container not found")

            home_odd_elem = odds_container.find("span", class_="odd-home")
            draw_odd_elem = odds_container.find("span", class_="odd-draw")
            away_odd_elem = odds_container.find("span", class_="odd-away")

            if not all([home_odd_elem, draw_odd_elem, away_odd_elem]):
                raise ScrapingParseException("Odds elements not found")

            assert home_odd_elem is not None
            assert draw_odd_elem is not None
            assert away_odd_elem is not None
            home_odds = float(home_odd_elem.get_text(strip=True))
            draw_odds = float(draw_odd_elem.get_text(strip=True))
            away_odds = float(away_odd_elem.get_text(strip=True))

            self._validate_odds(home_odds, draw_odds, away_odds)

            kickoff_elem = soup.find("div", class_="kickoff")
            kickoff = kickoff_elem.get_text(strip=True) if kickoff_elem else None

            return {
                "home_team": home_team,
                "away_team": away_team,
                "home_win_odds": home_odds,
                "draw_odds": draw_odds,
                "away_win_odds": away_odds,
                "kickoff": kickoff,
                "league": "Unknown",  # Will be set by caller
            }

        except (ValueError, AttributeError) as e:
            raise ScrapingParseException(f"Failed to parse match row: {e}")

    def _validate_odds(self, home: float, draw: float, away: float) -> None:
        """Validate odds are reasonable"""
        if home <= 1.0 or draw <= 1.0 or away <= 1.0:
            raise ScrapingParseException(f"Invalid odds: home={home}, draw={draw}, away={away}")
        if home > 100.0 or draw > 100.0 or away > 100.0:
            raise ScrapingParseException(f"Odds too high: home={home}, draw={draw}, away={away}")
```

**Step 2: Commit**

```bash
git add backend/app/scrapers/superbet_scraper.py
git commit -m "feat: expand Superbet scraper to all football matches"
```

---

## Task 4: Create Value Filter Service

**Files:**
- Create: `backend/app/services/value_filter_service.py`

**Step 1: Create the value filter service**

Create `backend/app/services/value_filter_service.py`:

```python
"""Service for filtering matches by betting value using Dixon-Coles model."""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from app.adapters.dixon_coles_adapter import predict_match_dixon_coles
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ValueBet:
    """A match with calculated betting value."""
    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff: datetime
    home_odds: float
    draw_odds: float
    away_odds: float
    best_bet: str  # "Home", "Draw", "Away"
    odds: float  # Odds for best bet
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    news_summary: Optional[str] = None
    key_factors: Optional[list[str]] = None


def calculate_implied_probability(odds: float) -> float:
    """Calculate implied probability from decimal odds."""
    return 1.0 / odds


def calculate_edge(model_prob: float, implied_prob: float) -> float:
    """Calculate edge (model probability - implied probability)."""
    return model_prob - implied_prob


def find_value_bets(
    matches: list[dict],
    min_edge: float = None,
    max_bets: int = None,
    daily_budget: float = None,
) -> list[ValueBet]:
    """
    Filter matches for value bets using Dixon-Coles model.

    Args:
        matches: List of match dicts with odds
        min_edge: Minimum edge threshold (default from config)
        max_bets: Maximum number of bets to return (default from config)
        daily_budget: Total daily budget in RON (default from config)

    Returns:
        List of ValueBet objects sorted by edge descending
    """
    min_edge = min_edge or settings.min_edge_threshold
    max_bets = max_bets or settings.max_value_bets
    daily_budget = daily_budget or settings.daily_budget_ron

    value_bets = []

    for idx, match in enumerate(matches):
        home_team = match.get("home_team", "")
        away_team = match.get("away_team", "")
        home_odds = match.get("home_win_odds", 0)
        draw_odds = match.get("draw_odds", 0)
        away_odds = match.get("away_win_odds", 0)

        if not all([home_team, away_team, home_odds, draw_odds, away_odds]):
            continue

        try:
            # Get Dixon-Coles predictions
            prediction = predict_match_dixon_coles(home_team, away_team)

            if "error" in prediction:
                logger.debug(f"Skipping {home_team} vs {away_team}: {prediction['error']}")
                continue

            probs = prediction.get("probabilities", {})
            home_prob = probs.get("home_win", 0)
            draw_prob = probs.get("draw", 0)
            away_prob = probs.get("away_win", 0)

            # Calculate edges for each outcome
            home_implied = calculate_implied_probability(home_odds)
            draw_implied = calculate_implied_probability(draw_odds)
            away_implied = calculate_implied_probability(away_odds)

            home_edge = calculate_edge(home_prob, home_implied)
            draw_edge = calculate_edge(draw_prob, draw_implied)
            away_edge = calculate_edge(away_prob, away_implied)

            # Find best edge
            edges = [
                ("Home", home_odds, home_edge, home_prob, home_implied),
                ("Draw", draw_odds, draw_edge, draw_prob, draw_implied),
                ("Away", away_odds, away_edge, away_prob, away_implied),
            ]
            best = max(edges, key=lambda x: x[2])
            best_bet, odds, edge, model_prob, implied_prob = best

            # Skip if edge below threshold
            if edge < min_edge:
                continue

            # Parse kickoff
            kickoff_str = match.get("kickoff", "")
            try:
                kickoff = datetime.fromisoformat(kickoff_str) if kickoff_str else datetime.now()
            except (ValueError, TypeError):
                kickoff = datetime.now()

            value_bets.append(ValueBet(
                match_id=match.get("match_id", idx + 1),
                home_team=home_team,
                away_team=away_team,
                league=match.get("league", "Unknown"),
                kickoff=kickoff,
                home_odds=home_odds,
                draw_odds=draw_odds,
                away_odds=away_odds,
                best_bet=best_bet,
                odds=odds,
                edge_percent=round(edge * 100, 2),
                model_probability=round(model_prob, 4),
                implied_probability=round(implied_prob, 4),
                stake_ron=0,  # Will be calculated after filtering
            ))

        except Exception as e:
            logger.warning(f"Error analyzing {home_team} vs {away_team}: {e}")
            continue

    # Sort by edge descending and take top N
    value_bets.sort(key=lambda x: x.edge_percent, reverse=True)
    top_bets = value_bets[:max_bets]

    # Calculate stakes (equal split of daily budget)
    if top_bets:
        stake_per_bet = round(daily_budget / len(top_bets), 2)
        for bet in top_bets:
            bet.stake_ron = stake_per_bet

    logger.info(f"Found {len(top_bets)} value bets from {len(matches)} matches")
    return top_bets


def calculate_potential_win(stake: float, odds: float) -> float:
    """Calculate potential win from stake and odds."""
    return round(stake * odds, 2)


def calculate_profit(stake: float, odds: float, won: bool) -> float:
    """Calculate profit/loss from a bet."""
    if won:
        return round(stake * (odds - 1), 2)
    return -stake
```

**Step 2: Run linting**

```bash
black backend/app/services/value_filter_service.py
ruff check backend/app/services/value_filter_service.py --fix
```

**Step 3: Commit**

```bash
git add backend/app/services/value_filter_service.py
git commit -m "feat: add value filter service with Dixon-Coles edge calculation"
```

---

## Task 5: Create Telegram Service

**Files:**
- Create: `backend/app/services/telegram_service.py`

**Step 1: Create the Telegram service**

Create `backend/app/services/telegram_service.py`:

```python
"""Service for sending Telegram notifications."""

import logging
from datetime import date
from typing import Optional

from telegram import Bot
from telegram.error import TelegramError

from app.config import settings
from app.services.value_filter_service import ValueBet, calculate_potential_win

logger = logging.getLogger(__name__)


class TelegramService:
    """Service for sending betting notifications to Telegram."""

    def __init__(self):
        self.bot = Bot(token=settings.telegram_bot_token) if settings.telegram_bot_token else None
        self.chat_id = settings.telegram_chat_id

    async def send_message(self, message: str) -> bool:
        """Send a message to the configured chat."""
        if not self.bot or not self.chat_id:
            logger.warning("Telegram not configured, skipping message")
            return False

        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode="HTML",
            )
            logger.info("Telegram message sent successfully")
            return True
        except TelegramError as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    async def send_daily_value_bets(
        self,
        value_bets: list[ValueBet],
        target_date: date,
        yesterday_summary: Optional[dict] = None,
    ) -> bool:
        """Send daily value bets notification."""
        if not value_bets:
            message = f"🎯 <b>Value Bets ({target_date.strftime('%b %d')})</b>\n\n"
            message += "No value bets found today."
        else:
            total_budget = sum(bet.stake_ron for bet in value_bets)
            message = f"🎯 <b>Value Bets ({target_date.strftime('%b %d')})</b> - Budget: {total_budget:.0f} RON\n\n"

            for i, bet in enumerate(value_bets, 1):
                kickoff_str = bet.kickoff.strftime("%H:%M")
                potential_win = calculate_potential_win(bet.stake_ron, bet.odds)

                message += f"<b>{i}. {bet.home_team} vs {bet.away_team}</b> ({kickoff_str})\n"
                message += f"📊 {bet.best_bet} @ {bet.odds:.2f} | Edge: {bet.edge_percent:.1f}%\n"
                message += f"💰 Stake: {bet.stake_ron:.0f} RON → Win: {potential_win:.0f} RON\n"

                if bet.news_summary:
                    # Truncate long summaries
                    summary = bet.news_summary[:100] + "..." if len(bet.news_summary) > 100 else bet.news_summary
                    message += f"ℹ️ {summary}\n"
                elif bet.key_factors:
                    factor = bet.key_factors[0] if bet.key_factors else ""
                    if factor:
                        message += f"ℹ️ {factor}\n"

                message += "\n"

        # Add yesterday's summary if available
        if yesterday_summary:
            won = yesterday_summary.get("won", 0)
            total = yesterday_summary.get("total", 0)
            profit = yesterday_summary.get("profit_ron", 0)
            sign = "+" if profit >= 0 else ""
            message += f"📈 Yesterday: {won}/{total} won ({sign}{profit:.0f} RON)"

        return await self.send_message(message)

    async def send_results_summary(
        self,
        results: list[dict],
        target_date: date,
        monthly_profit: float,
    ) -> bool:
        """Send daily results summary notification."""
        message = f"📊 <b>Results ({target_date.strftime('%b %d')})</b>\n\n"

        total_profit = 0
        won_count = 0
        total_count = len(results)

        for result in results:
            outcome = result.get("outcome", "")
            home_team = result.get("home_team", "")
            away_team = result.get("away_team", "")
            home_score = result.get("home_score", 0)
            away_score = result.get("away_score", 0)
            best_bet = result.get("best_bet", "")
            odds = result.get("odds", 0)
            profit = result.get("profit_ron", 0)

            total_profit += profit

            if outcome == "won":
                won_count += 1
                emoji = "✅"
                profit_str = f"+{profit:.0f} RON"
            elif outcome == "lost":
                emoji = "❌"
                profit_str = f"{profit:.0f} RON"
            else:
                emoji = "⚪"
                profit_str = "void"

            message += f"{emoji} {home_team} {home_score}-{away_score} {away_team} ({best_bet} @ {odds:.2f})\n"
            message += f"   {profit_str}\n\n"

        # Summary
        win_rate = (won_count / total_count * 100) if total_count > 0 else 0
        sign = "+" if total_profit >= 0 else ""
        monthly_sign = "+" if monthly_profit >= 0 else ""

        message += f"<b>Record:</b> {won_count}/{total_count} ({win_rate:.0f}%)\n"
        message += f"<b>Day P/L:</b> {sign}{total_profit:.0f} RON\n"
        message += f"<b>Month P/L:</b> {monthly_sign}{monthly_profit:.0f} RON"

        return await self.send_message(message)


# Global instance
_telegram_service: Optional[TelegramService] = None


def get_telegram_service() -> TelegramService:
    """Get or create TelegramService instance."""
    global _telegram_service
    if _telegram_service is None:
        _telegram_service = TelegramService()
    return _telegram_service
```

**Step 2: Run linting**

```bash
black backend/app/services/telegram_service.py
ruff check backend/app/services/telegram_service.py --fix
```

**Step 3: Commit**

```bash
git add backend/app/services/telegram_service.py
git commit -m "feat: add Telegram notification service"
```

---

## Task 6: Create Scheduler and Jobs

**Files:**
- Create: `backend/app/services/scheduler_service.py`
- Create: `backend/app/jobs/__init__.py`
- Create: `backend/app/jobs/daily_value_bets_job.py`
- Create: `backend/app/jobs/results_checker_job.py`

**Step 1: Create scheduler service**

Create `backend/app/services/scheduler_service.py`:

```python
"""Scheduler service for running periodic jobs."""

import logging
from typing import Optional

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None


def get_scheduler() -> AsyncIOScheduler:
    """Get or create the scheduler instance."""
    global _scheduler
    if _scheduler is None:
        timezone = pytz.timezone(settings.scheduler_timezone)
        _scheduler = AsyncIOScheduler(timezone=timezone)
        logger.info(f"Created scheduler with timezone: {settings.scheduler_timezone}")
    return _scheduler


def start_scheduler() -> None:
    """Start the scheduler if not already running."""
    scheduler = get_scheduler()
    if not scheduler.running:
        scheduler.start()
        logger.info("Scheduler started")


def shutdown_scheduler() -> None:
    """Shutdown the scheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown()
        logger.info("Scheduler shutdown")
    _scheduler = None
```

**Step 2: Create jobs package**

Create `backend/app/jobs/__init__.py`:

```python
"""Scheduled jobs for the betting optimizer."""

from app.jobs.daily_value_bets_job import schedule_daily_value_bets_job
from app.jobs.results_checker_job import schedule_results_checker_job

__all__ = ["schedule_daily_value_bets_job", "schedule_results_checker_job"]
```

**Step 3: Create daily value bets job**

Create `backend/app/jobs/daily_value_bets_job.py`:

```python
"""Daily job to scrape matches, find value bets, and send Telegram notification."""

import logging
from datetime import date, datetime, timedelta, timezone

from app.adapters.news_sentiment_adapter import fetch_match_research
from app.config import settings
from app.scrapers.superbet_scraper import SuperbetScraper
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service
from app.services.value_filter_service import find_value_bets

logger = logging.getLogger(__name__)


async def run_daily_value_bets_job() -> None:
    """Run the daily value bets job."""
    logger.info("Starting daily value bets job")

    try:
        # 1. Scrape all football matches
        scraper = SuperbetScraper()
        matches = await scraper.scrape_all_football()
        logger.info(f"Scraped {len(matches)} matches")

        if not matches:
            logger.warning("No matches scraped, skipping")
            return

        # 2. Find value bets
        value_bets = find_value_bets(matches)
        logger.info(f"Found {len(value_bets)} value bets")

        # 3. Enhance top bets with LLM news (only for value bets to save credits)
        for bet in value_bets:
            try:
                research = await fetch_match_research(
                    bet.match_id,
                    bet.home_team,
                    bet.away_team,
                )
                # Extract key factors for notification
                if research.key_factors:
                    bet.key_factors = research.key_factors[:2]
                # Create news summary from key factors
                if research.news_items:
                    # Summarize injuries/suspensions
                    negative_news = [
                        n.headline for n in research.news_items
                        if n.sentiment == "negative" and n.category in ("injury", "suspension")
                    ]
                    if negative_news:
                        bet.news_summary = "; ".join(negative_news[:2])
            except Exception as e:
                logger.warning(f"Failed to get research for {bet.home_team} vs {bet.away_team}: {e}")

        # 4. Get yesterday's summary (placeholder - implement with DB later)
        yesterday_summary = None  # TODO: Get from recommendation repository

        # 5. Send Telegram notification
        telegram = get_telegram_service()
        await telegram.send_daily_value_bets(
            value_bets=value_bets,
            target_date=date.today(),
            yesterday_summary=yesterday_summary,
        )

        # 6. Save recommendations to database (placeholder)
        # TODO: Save to recommendation repository

        logger.info("Daily value bets job completed successfully")

    except Exception as e:
        logger.error(f"Daily value bets job failed: {e}")
        raise


def schedule_daily_value_bets_job() -> None:
    """Schedule the daily value bets job."""
    scheduler = get_scheduler()

    scheduler.add_job(
        run_daily_value_bets_job,
        trigger="cron",
        hour=settings.daily_scrape_hour,
        minute=settings.daily_scrape_minute,
        id="daily_value_bets",
        replace_existing=True,
    )

    logger.info(
        f"Scheduled daily value bets job at "
        f"{settings.daily_scrape_hour:02d}:{settings.daily_scrape_minute:02d} "
        f"{settings.scheduler_timezone}"
    )
```

**Step 4: Create results checker job**

Create `backend/app/jobs/results_checker_job.py`:

```python
"""Job to check match results and update recommendations."""

import logging
from datetime import date, datetime, timedelta, timezone

import httpx

from app.config import settings
from app.services.scheduler_service import get_scheduler
from app.services.telegram_service import get_telegram_service

logger = logging.getLogger(__name__)

# Free football results API (football-data.org free tier)
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/matches"


async def fetch_match_result(
    home_team: str,
    away_team: str,
    match_date: date,
) -> dict | None:
    """Fetch match result from football-data.org API."""
    # Note: This is a placeholder. In production, you'd need proper team name matching
    # and potentially a paid API for better coverage.
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                FOOTBALL_DATA_URL,
                params={
                    "dateFrom": match_date.isoformat(),
                    "dateTo": match_date.isoformat(),
                },
                headers={
                    "X-Auth-Token": settings.football_data_api_key
                    if hasattr(settings, "football_data_api_key")
                    else "",
                },
            )

            if response.status_code != 200:
                logger.warning(f"Football data API returned {response.status_code}")
                return None

            data = response.json()
            matches = data.get("matches", [])

            # Try to find matching match (simplified matching)
            for match in matches:
                home = match.get("homeTeam", {}).get("name", "").lower()
                away = match.get("awayTeam", {}).get("name", "").lower()

                if home_team.lower() in home and away_team.lower() in away:
                    score = match.get("score", {}).get("fullTime", {})
                    return {
                        "home_score": score.get("home"),
                        "away_score": score.get("away"),
                        "status": match.get("status"),
                    }

    except Exception as e:
        logger.error(f"Error fetching match result: {e}")

    return None


def determine_outcome(
    best_bet: str,
    home_score: int,
    away_score: int,
) -> str:
    """Determine if the bet won or lost."""
    if home_score is None or away_score is None:
        return "void"

    if best_bet == "Home":
        return "won" if home_score > away_score else "lost"
    elif best_bet == "Away":
        return "won" if away_score > home_score else "lost"
    elif best_bet == "Draw":
        return "won" if home_score == away_score else "lost"

    return "void"


async def run_results_checker_job() -> None:
    """Run the results checker job."""
    logger.info("Starting results checker job")

    try:
        # TODO: Get pending recommendations from database
        # pending_recs = await get_pending_results(session)

        # Placeholder for now
        results = []
        monthly_profit = 0.0

        # Send results summary
        if results:
            telegram = get_telegram_service()
            yesterday = date.today() - timedelta(days=1)
            await telegram.send_results_summary(
                results=results,
                target_date=yesterday,
                monthly_profit=monthly_profit,
            )

        logger.info("Results checker job completed")

    except Exception as e:
        logger.error(f"Results checker job failed: {e}")
        raise


def schedule_results_checker_job() -> None:
    """Schedule the results checker job."""
    scheduler = get_scheduler()

    scheduler.add_job(
        run_results_checker_job,
        trigger="cron",
        hour=settings.results_check_hour,
        minute=settings.results_check_minute,
        id="results_checker",
        replace_existing=True,
    )

    logger.info(
        f"Scheduled results checker job at "
        f"{settings.results_check_hour:02d}:{settings.results_check_minute:02d} "
        f"{settings.scheduler_timezone}"
    )
```

**Step 5: Run linting**

```bash
black backend/app/services/scheduler_service.py backend/app/jobs/
ruff check backend/app/services/scheduler_service.py backend/app/jobs/ --fix
```

**Step 6: Commit**

```bash
git add backend/app/services/scheduler_service.py backend/app/jobs/
git commit -m "feat: add scheduler and daily jobs for value bets and results"
```

---

## Task 7: Integrate Scheduler with FastAPI

**Files:**
- Modify: `backend/app/main.py`

**Step 1: Add scheduler startup/shutdown to main.py**

Add imports at top of `backend/app/main.py`:

```python
from app.jobs import schedule_daily_value_bets_job, schedule_results_checker_job
from app.services.scheduler_service import get_scheduler, start_scheduler, shutdown_scheduler
```

Add to the `lifespan` context manager (or create one if it doesn't exist):

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting application...")

    # Start scheduler and register jobs
    schedule_daily_value_bets_job()
    schedule_results_checker_job()
    start_scheduler()

    yield

    # Shutdown
    logger.info("Shutting down application...")
    shutdown_scheduler()
```

Make sure the FastAPI app uses this lifespan:

```python
app = FastAPI(
    title="Betting Optimizer API",
    lifespan=lifespan,
    # ... other settings
)
```

**Step 2: Add manual trigger endpoints**

Add these endpoints for testing:

```python
@app.post("/api/jobs/value-bets/trigger", tags=["Jobs"])
async def trigger_value_bets_job():
    """Manually trigger the daily value bets job."""
    from app.jobs.daily_value_bets_job import run_daily_value_bets_job
    await run_daily_value_bets_job()
    return {"status": "completed"}


@app.post("/api/jobs/results-checker/trigger", tags=["Jobs"])
async def trigger_results_checker_job():
    """Manually trigger the results checker job."""
    from app.jobs.results_checker_job import run_results_checker_job
    await run_results_checker_job()
    return {"status": "completed"}
```

**Step 3: Commit**

```bash
git add backend/app/main.py
git commit -m "feat: integrate scheduler with FastAPI startup/shutdown"
```

---

## Task 8: Add Value Bets API Endpoint

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/app/models/match.py`

**Step 1: Add ValueBet model to match.py**

Add to `backend/app/models/match.py`:

```python
class ValueBetResponse(BaseModel):
    """Response model for a value bet."""
    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff: str
    home_odds: float
    draw_odds: float
    away_odds: float
    best_bet: str
    odds: float
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    potential_win_ron: float
    news_summary: Optional[str] = None
    key_factors: Optional[list[str]] = None


class ValueBetsResponse(BaseModel):
    """Response model for value bets endpoint."""
    value_bets: list[ValueBetResponse]
    total_matches_analyzed: int
    daily_budget_ron: float
    min_edge_threshold: float


class AllMatchesResponse(BaseModel):
    """Response model for all matches endpoint."""
    matches: list[Match]
    total: int
```

**Step 2: Add endpoints to main.py**

```python
from app.services.value_filter_service import find_value_bets, calculate_potential_win


@app.get("/api/matches/value", response_model=ValueBetsResponse, tags=["Matches"])
async def get_value_bets():
    """Get today's value bets (top 10 matches with edge >= 10%)."""
    # Get matches (use cached if available)
    matches = await get_matches()

    # Convert to dict format for value filter
    matches_data = [
        {
            "match_id": m.id,
            "home_team": m.home_team,
            "away_team": m.away_team,
            "league": m.league or "Unknown",
            "home_win_odds": m.odds.get("1", 0) if isinstance(m.odds, dict) else m.odds.__dict__.get("_1", 0),
            "draw_odds": m.odds.get("X", 0) if isinstance(m.odds, dict) else m.odds.__dict__.get("X", 0),
            "away_win_odds": m.odds.get("2", 0) if isinstance(m.odds, dict) else m.odds.__dict__.get("_2", 0),
            "kickoff": m.kickoff,
        }
        for m in matches
    ]

    # Find value bets
    value_bets = find_value_bets(matches_data)

    # Convert to response model
    response_bets = [
        ValueBetResponse(
            match_id=bet.match_id,
            home_team=bet.home_team,
            away_team=bet.away_team,
            league=bet.league,
            kickoff=bet.kickoff.isoformat() if hasattr(bet.kickoff, 'isoformat') else str(bet.kickoff),
            home_odds=bet.home_odds,
            draw_odds=bet.draw_odds,
            away_odds=bet.away_odds,
            best_bet=bet.best_bet,
            odds=bet.odds,
            edge_percent=bet.edge_percent,
            model_probability=bet.model_probability,
            implied_probability=bet.implied_probability,
            stake_ron=bet.stake_ron,
            potential_win_ron=calculate_potential_win(bet.stake_ron, bet.odds),
            news_summary=bet.news_summary,
            key_factors=bet.key_factors,
        )
        for bet in value_bets
    ]

    return ValueBetsResponse(
        value_bets=response_bets,
        total_matches_analyzed=len(matches_data),
        daily_budget_ron=settings.daily_budget_ron,
        min_edge_threshold=settings.min_edge_threshold * 100,
    )


@app.post("/api/matches/{match_id}/analyze", tags=["Matches"])
async def analyze_match_on_demand(match_id: int):
    """Analyze a specific match on-demand (triggers LLM research)."""
    matches = await get_matches()

    # Find the match
    match = next((m for m in matches if m.id == match_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    # Get LLM research
    research = await fetch_match_research(
        match_id,
        match.home_team,
        match.away_team,
        force_refresh=True,
    )

    # Calculate edge
    from app.adapters.dixon_coles_adapter import predict_match_dixon_coles

    prediction = predict_match_dixon_coles(match.home_team, match.away_team)

    return {
        "match_id": match_id,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "research": research,
        "prediction": prediction,
    }
```

**Step 3: Commit**

```bash
git add backend/app/main.py backend/app/models/match.py
git commit -m "feat: add value bets and on-demand analysis endpoints"
```

---

## Task 9: Update Frontend Types

**Files:**
- Modify: `frontend/src/types/index.ts`

**Step 1: Add value bet types**

Add to `frontend/src/types/index.ts`:

```typescript
// Value Bet types
export interface ValueBet {
  match_id: number;
  home_team: string;
  away_team: string;
  league: string;
  kickoff: string;
  home_odds: number;
  draw_odds: number;
  away_odds: number;
  best_bet: "Home" | "Draw" | "Away";
  odds: number;
  edge_percent: number;
  model_probability: number;
  implied_probability: number;
  stake_ron: number;
  potential_win_ron: number;
  news_summary?: string;
  key_factors?: string[];
}

export interface ValueBetsResponse {
  value_bets: ValueBet[];
  total_matches_analyzed: number;
  daily_budget_ron: number;
  min_edge_threshold: number;
}

export interface AnalyzedMatch extends Match {
  edge_percent?: number;
  best_bet?: string;
  model_probability?: number;
  implied_probability?: number;
  is_analyzed: boolean;
  news_summary?: string;
  key_factors?: string[];
}
```

**Step 2: Update API service**

Add to `frontend/src/services/api.ts`:

```typescript
import type { ValueBetsResponse, AnalyzedMatch } from "../types";

export const fetchValueBets = async (): Promise<ValueBetsResponse> => {
  const response = await api.get<ValueBetsResponse>("/matches/value");
  return response.data;
};

export const analyzeMatchOnDemand = async (
  matchId: number
): Promise<AnalyzedMatch> => {
  const response = await api.post<AnalyzedMatch>(`/matches/${matchId}/analyze`);
  return response.data;
};
```

**Step 3: Commit**

```bash
git add frontend/src/types/index.ts frontend/src/services/api.ts
git commit -m "feat: add value bet types and API functions"
```

---

## Task 10: Create Value Bets UI Component

**Files:**
- Create: `frontend/src/components/ValueBetCard.tsx`
- Create: `frontend/src/pages/ValueBets.tsx`
- Modify: `frontend/src/App.tsx`

**Step 1: Create ValueBetCard component**

Create `frontend/src/components/ValueBetCard.tsx`:

```tsx
import type { ValueBet } from "../types";

interface ValueBetCardProps {
  bet: ValueBet;
}

export function ValueBetCard({ bet }: ValueBetCardProps) {
  const kickoffDate = new Date(bet.kickoff);
  const kickoffStr = kickoffDate.toLocaleTimeString("ro-RO", {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="border rounded-lg p-4 bg-white shadow-sm hover:shadow-md transition-shadow">
      <div className="flex justify-between items-start mb-2">
        <span className="text-sm text-gray-500">{bet.league}</span>
        <span className="text-sm font-medium">{kickoffStr}</span>
      </div>

      <h3 className="font-semibold text-lg mb-2">
        {bet.home_team} vs {bet.away_team}
      </h3>

      <div className="flex items-center gap-2 mb-2">
        <span className="bg-green-100 text-green-800 px-2 py-1 rounded text-sm font-medium">
          {bet.best_bet} @ {bet.odds.toFixed(2)}
        </span>
        <span className="bg-blue-100 text-blue-800 px-2 py-1 rounded text-sm">
          Edge: {bet.edge_percent.toFixed(1)}%
        </span>
      </div>

      <div className="text-sm text-gray-600 mb-2">
        💰 Stake: {bet.stake_ron.toFixed(0)} RON → Win: {bet.potential_win_ron.toFixed(0)} RON
      </div>

      {bet.news_summary && (
        <div className="text-sm text-amber-700 bg-amber-50 p-2 rounded">
          ⚠️ {bet.news_summary}
        </div>
      )}

      {bet.key_factors && bet.key_factors.length > 0 && !bet.news_summary && (
        <div className="text-sm text-gray-600 bg-gray-50 p-2 rounded">
          ℹ️ {bet.key_factors[0]}
        </div>
      )}
    </div>
  );
}
```

**Step 2: Create ValueBets page**

Create `frontend/src/pages/ValueBets.tsx`:

```tsx
import { useEffect, useState } from "react";
import { fetchValueBets, fetchMatches, analyzeMatchOnDemand } from "../services/api";
import { ValueBetCard } from "../components/ValueBetCard";
import type { ValueBet, Match } from "../types";

type TabType = "value" | "all";

export function ValueBets() {
  const [activeTab, setActiveTab] = useState<TabType>("value");
  const [valueBets, setValueBets] = useState<ValueBet[]>([]);
  const [allMatches, setAllMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [analyzingId, setAnalyzingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({ totalAnalyzed: 0, budget: 0, threshold: 0 });

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [valueResponse, matchesResponse] = await Promise.all([
        fetchValueBets(),
        fetchMatches(),
      ]);
      setValueBets(valueResponse.value_bets);
      setAllMatches(matchesResponse);
      setStats({
        totalAnalyzed: valueResponse.total_matches_analyzed,
        budget: valueResponse.daily_budget_ron,
        threshold: valueResponse.min_edge_threshold,
      });
    } catch (err) {
      setError("Failed to load data");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyze = async (matchId: number) => {
    setAnalyzingId(matchId);
    try {
      await analyzeMatchOnDemand(matchId);
      // Reload to get updated data
      await loadData();
    } catch (err) {
      console.error("Failed to analyze match:", err);
    } finally {
      setAnalyzingId(null);
    }
  };

  if (loading) {
    return <div className="p-4">Loading...</div>;
  }

  if (error) {
    return <div className="p-4 text-red-600">{error}</div>;
  }

  return (
    <div className="p-4 max-w-4xl mx-auto">
      <h1 className="text-2xl font-bold mb-4">Betting Optimizer</h1>

      {/* Tabs */}
      <div className="flex gap-2 mb-4">
        <button
          onClick={() => setActiveTab("value")}
          className={`px-4 py-2 rounded ${
            activeTab === "value"
              ? "bg-blue-600 text-white"
              : "bg-gray-200 text-gray-700"
          }`}
        >
          Value Bets ({valueBets.length})
        </button>
        <button
          onClick={() => setActiveTab("all")}
          className={`px-4 py-2 rounded ${
            activeTab === "all"
              ? "bg-blue-600 text-white"
              : "bg-gray-200 text-gray-700"
          }`}
        >
          All Matches ({allMatches.length})
        </button>
      </div>

      {/* Stats bar */}
      {activeTab === "value" && (
        <div className="bg-blue-50 p-3 rounded mb-4 text-sm">
          📊 Analyzed {stats.totalAnalyzed} matches | Budget: {stats.budget} RON |
          Min Edge: {stats.threshold}%
        </div>
      )}

      {/* Content */}
      {activeTab === "value" ? (
        <div className="space-y-4">
          {valueBets.length === 0 ? (
            <div className="text-center text-gray-500 py-8">
              No value bets found today
            </div>
          ) : (
            valueBets.map((bet) => <ValueBetCard key={bet.match_id} bet={bet} />)
          )}
        </div>
      ) : (
        <div className="space-y-4">
          {allMatches.map((match) => (
            <div
              key={match.id}
              className="border rounded-lg p-4 bg-white shadow-sm"
            >
              <div className="flex justify-between items-start mb-2">
                <span className="text-sm text-gray-500">
                  {match.league || "Unknown League"}
                </span>
                <span className="text-sm">
                  {new Date(match.kickoff).toLocaleTimeString("ro-RO", {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </span>
              </div>
              <h3 className="font-semibold mb-2">
                {match.home_team} vs {match.away_team}
              </h3>
              <div className="flex justify-between items-center">
                <div className="text-sm text-gray-600">
                  1: {match.odds["1"]} | X: {match.odds["X"]} | 2: {match.odds["2"]}
                </div>
                <button
                  onClick={() => handleAnalyze(match.id)}
                  disabled={analyzingId === match.id}
                  className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded text-sm disabled:opacity-50"
                >
                  {analyzingId === match.id ? "Analyzing..." : "🔍 Analyze"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
```

**Step 3: Update App.tsx routes**

Add route to `frontend/src/App.tsx`:

```tsx
import { ValueBets } from "./pages/ValueBets";

// In routes:
<Route path="/value-bets" element={<ValueBets />} />
// Make it the default:
<Route path="/" element={<Navigate to="/value-bets" replace />} />
```

**Step 4: Commit**

```bash
git add frontend/src/components/ValueBetCard.tsx frontend/src/pages/ValueBets.tsx frontend/src/App.tsx
git commit -m "feat: add Value Bets UI with tabs and analyze button"
```

---

## Task 11: Test End-to-End

**Step 1: Start backend**

```bash
cd backend && source venv/bin/activate
uvicorn app.main:app --reload
```

**Step 2: Test value bets endpoint**

```bash
curl http://localhost:8000/api/matches/value | jq
```

**Step 3: Test manual job trigger**

```bash
curl -X POST http://localhost:8000/api/jobs/value-bets/trigger
```

Check Telegram for notification.

**Step 4: Start frontend**

```bash
cd frontend && npm run dev
```

**Step 5: Verify UI**

- Open http://localhost:5173
- Check Value Bets tab shows top 10
- Check All Matches tab shows full list
- Click Analyze button and verify it works

**Step 6: Final commit**

```bash
git add -A
git commit -m "chore: complete worldwide value bets implementation"
```

---

## Summary

| Task | Description |
|------|-------------|
| 1 | Add Telegram and scheduler dependencies |
| 2 | Add Recommendation database model |
| 3 | Expand Superbet scraper for all football |
| 4 | Create value filter service |
| 5 | Create Telegram service |
| 6 | Create scheduler and jobs |
| 7 | Integrate scheduler with FastAPI |
| 8 | Add value bets API endpoint |
| 9 | Update frontend types |
| 10 | Create Value Bets UI component |
| 11 | Test end-to-end |

**Total commits:** ~11
