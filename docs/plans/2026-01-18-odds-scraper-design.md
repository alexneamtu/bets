# Odds Scraper System Design

**Date**: 2026-01-18
**Author**: Design Session
**Status**: Approved for Implementation

## Executive Summary

Design for a Playwright-based odds scraping system that extracts 1X2 betting odds from Superbet.ro to enhance prediction accuracy. The system prioritizes on-demand scraping with graceful fallbacks, historical data tracking for closing line value analysis, and robust error handling.

**Key Decisions:**
- Start with Superbet.ro only (prove concept, expand later)
- Scrape 1X2 markets only (matches Poisson model output)
- On-demand scraping triggered by user requests
- Store historical odds in PostgreSQL for CLV analysis
- Use Playwright with stealth mode for anti-bot protection
- Graceful fallback: fresh scrape → cached data → mock data

---

## 1. High-Level Architecture

### Components

**1. Scraper Service** (`app/scrapers/superbet_scraper.py`)
- Playwright-based scraper with stealth configuration
- Extracts 1X2 odds for Romanian Liga 1 matches
- Returns structured Match objects matching existing schema
- Handles site navigation, dynamic content loading, parsing

**2. Odds Repository** (`app/repositories/odds_repository.py`)
- Database layer for storing/retrieving odds
- Tracks historical odds with timestamps
- Queries for freshness checks and historical analysis
- Manages `is_latest` flag for efficient queries

**3. Scraping Coordinator** (`app/services/scraping_service.py`)
- Orchestrates on-demand scraping workflow
- Manages cache freshness logic (15-minute threshold)
- Handles fallback hierarchy with metadata
- Returns data with freshness indicators
- Implements rate limiting protection

**4. Database Schema**
- `scraped_odds` table: historical odds snapshots
- `scrape_jobs` table: scraping metadata and health tracking
- Links to planned `matches` table
- Indexed for fast lookups

### Integration Point

The existing `odds_harvester_adapter.py` will call the new `ScrapingService` instead of generating mock data. The API flow remains unchanged for the frontend - additive metadata only.

### Data Flow

```
User requests matches
    ↓
odds_harvester_adapter.get_matches()
    ↓
ScrapingService.get_matches_with_odds()
    ↓
Check database for cached odds (< 15 min old)?
    ↓ Yes: Return cached
    ↓ No: Scrape
SuperbetScraper.scrape_liga1_matches()
    ↓
Parse HTML → Validate data
    ↓
OddsRepository.save_odds()
    ↓
Return matches + metadata
```

---

## 2. Database Schema

### scraped_odds Table

```sql
CREATE TABLE scraped_odds (
    id SERIAL PRIMARY KEY,
    match_id INTEGER REFERENCES matches(id) ON DELETE CASCADE,
    bookmaker VARCHAR(50) NOT NULL DEFAULT 'superbet',
    home_win_odds DECIMAL(5,2) NOT NULL CHECK (home_win_odds > 1.0),
    draw_odds DECIMAL(5,2) NOT NULL CHECK (draw_odds > 1.0),
    away_win_odds DECIMAL(5,2) NOT NULL CHECK (away_win_odds > 1.0),
    scraped_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_latest BOOLEAN DEFAULT true,

    CONSTRAINT valid_odds CHECK (
        home_win_odds > 1.0 AND
        draw_odds > 1.0 AND
        away_win_odds > 1.0
    )
);

-- Indexes for fast queries
CREATE INDEX idx_scraped_odds_match
    ON scraped_odds(match_id, scraped_at DESC);

CREATE INDEX idx_scraped_odds_latest
    ON scraped_odds(match_id, is_latest)
    WHERE is_latest = true;

CREATE INDEX idx_scraped_odds_bookmaker
    ON scraped_odds(bookmaker);
```

### scrape_jobs Table

```sql
CREATE TABLE scrape_jobs (
    id SERIAL PRIMARY KEY,
    status VARCHAR(20) NOT NULL, -- pending, success, failed
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    matches_found INTEGER DEFAULT 0,
    error_message TEXT,
    user_agent TEXT
);
```

### Design Rationale

1. **`is_latest` flag**: Enables efficient queries for most recent odds without expensive `MAX(scraped_at)` aggregations
2. **Separate `scrape_jobs` table**: Tracks scraping health for debugging, monitoring, and rate limiting
3. **Soft foreign key**: Can store odds before match record exists (create match on first scrape)
4. **Bookmaker field**: Future-proof for adding Bet365, etc.

### Data Operations

**On scrape:**
1. Insert new odds records
2. Set previous odds' `is_latest=false` for same match
3. Update scrape_job status

**On query:**
- Use `is_latest=true` index for instant lookup
- Filter by `scraped_at` for freshness checks

---

## 3. Playwright Scraper Implementation

### SuperbetScraper Class

**File**: `app/scrapers/superbet_scraper.py`

```python
class SuperbetScraper:
    """Scrapes 1X2 odds from Superbet.ro using Playwright with stealth"""

    async def scrape_liga1_matches(self) -> List[ScrapedMatch]:
        """
        Main scraping method

        Returns:
            List of matches with odds and metadata

        Raises:
            ScrapingBlockedException: Anti-bot detection triggered
            ScrapingTimeoutException: Scrape exceeded timeout
            ScrapingParseException: HTML structure changed
        """
```

### Stealth Configuration

1. **Anti-Detection Measures:**
   - `playwright-stealth` plugin for fingerprint randomization
   - Random user agents from realistic pool
   - Realistic mouse movements and scroll delays
   - Random viewport sizes
   - Browser fingerprint randomization

2. **Navigation Strategy:**
   - Direct navigation to Superbet.ro Liga 1 section
   - Wait for odds table to load (dynamic JavaScript content)
   - Use network idle state detection
   - Handle potential redirects or popups

### Scraping Process

1. **Launch browser** (headless in production)
2. **Navigate** to Superbet.ro Liga 1 page
3. **Wait** for odds table selector (max 30s)
4. **Extract data:**
   - Team names (home/away)
   - Kickoff times
   - 1X2 odds (home win, draw, away win)
5. **Handle pagination** if matches span multiple pages
6. **Validate** extracted data
7. **Return** structured matches

### Data Validation

- Verify odds > 1.0 (bookmaker minimum)
- Match team names against known Romanian Liga 1 teams
- Ensure kickoff time is in future
- Flag suspicious data: odds all 1.01, missing teams, etc.

### Error Handling

| Error Type | Retry? | Action |
|------------|--------|--------|
| Network timeout | Yes (1x) | Wait 5s, retry once |
| Selector not found (site update) | No | Log warning, return partial data |
| Captcha/block detected | No | Raise ScrapingBlockedException |
| No matches found | No | Return empty list (valid state) |
| Invalid odds data | No | Skip match, continue parsing |

### Configuration

Added to `app/config.py`:

```python
# Scraping settings
scraping_enabled: bool = True
scraping_timeout: int = 30
scraping_headless: bool = True
scraping_max_retries: int = 2
scraping_rate_limit_per_hour: int = 20

# User agent pool (realistic browsers)
scraping_user_agents: List[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)...",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)...",
    "Mozilla/5.0 (X11; Linux x86_64)..."
]
```

---

## 4. Scraping Coordinator Service

### ScrapingService Class

**File**: `app/services/scraping_service.py`

```python
class ScrapingService:
    """Orchestrates scraping with caching and fallback logic"""

    def __init__(
        self,
        scraper: SuperbetScraper,
        odds_repo: OddsRepository
    ):
        self.scraper = scraper
        self.odds_repo = odds_repo

    async def get_matches_with_odds(self) -> MatchesResponse:
        """
        Main entry point - returns matches with freshness metadata

        Returns:
            MatchesResponse with matches list and metadata
        """
```

### Freshness Logic

**Cache Check Algorithm:**

```python
1. Query database for is_latest=true odds
2. If found:
   a. Calculate age = now - scraped_at
   b. If age < 15 minutes:
      - Return cached data (FRESH)
   c. If age >= 15 minutes:
      - Trigger background scrape (async)
      - Return cached data with stale warning
3. If not found:
   - Scrape synchronously (user waits)
   - Store in database
   - Return fresh data
```

**Freshness Thresholds:**
- **Fresh**: < 15 minutes old
- **Stale**: 15-60 minutes old (trigger background refresh)
- **Expired**: > 60 minutes old (force scrape)

### Response Metadata

```python
@dataclass
class MatchesMetadata:
    data_source: str  # "scraped" | "cached" | "mock"
    scraped_at: datetime
    freshness: str  # "fresh" | "stale" | "mock"
    minutes_old: int
    matches_count: int

@dataclass
class MatchesResponse:
    matches: List[Match]
    metadata: MatchesMetadata
```

**API Response Example:**
```json
{
  "matches": [...],
  "metadata": {
    "data_source": "cached",
    "scraped_at": "2026-01-18T13:45:00Z",
    "freshness": "fresh",
    "minutes_old": 3,
    "matches_count": 8
  }
}
```

### Fallback Hierarchy

```
┌─────────────────┐
│ Try fresh scrape│
└────────┬────────┘
         │
    Success? ──Yes──> Return fresh data ✓
         │
         No (failed/timeout)
         │
         ▼
    ┌──────────────┐
    │ Has cached   │
    │ data?        │
    └───────┬──────┘
            │
       Yes  │  No
            │
    ┌───────▼──────┐        ┌──────────────┐
    │Return cached │        │ Return mock  │
    │(with warning)│        │ (log error)  │
    └──────────────┘        └──────────────┘
```

### Background Scraping

For stale cached data (15-60 min old):

```python
async def _trigger_background_scrape(self):
    """Non-blocking refresh of cached data"""
    asyncio.create_task(self._scrape_and_update())
    # Returns immediately, scrape happens in background
```

Benefits:
- Users get instant responses (cached data)
- Database updates in background
- Next request gets fresh data
- No waiting for scraping to complete

### Rate Limiting Protection

```python
async def _check_rate_limit(self) -> bool:
    """Prevent excessive scraping"""
    recent_jobs = await self.odds_repo.count_recent_scrapes(hours=1)

    if recent_jobs >= settings.scraping_rate_limit_per_hour:
        logger.warning(f"Rate limit reached: {recent_jobs} scrapes in last hour")
        return False  # Force cached data

    return True
```

**Rate Limit Rules:**
- Max 20 scrapes per hour (configurable)
- Prevents accidental DOS on Superbet
- Logs violations for monitoring
- Forces cached data when exceeded

---

## 5. Integration with Existing Code

### Update odds_harvester_adapter.py

**Current Implementation:**
```python
async def get_matches() -> List[Match]:
    # Falls back to mock data
    try:
        matches = await scrape_superbet_odds()
    except NotImplementedError:
        matches = generate_mock_matches()
```

**New Implementation:**
```python
async def get_matches() -> List[Match]:
    """Get matches with odds - now uses real scraping service"""
    async with _cache_lock:
        # Check in-memory cache first (5 min TTL)
        if "matches" in _match_cache:
            return _match_cache["matches"]

        # Initialize scraping service
        scraping_service = ScrapingService(
            scraper=SuperbetScraper(),
            odds_repo=OddsRepository()
        )

        # Get matches with freshness metadata
        response = await scraping_service.get_matches_with_odds()

        # Cache matches and metadata
        _match_cache["matches"] = response.matches
        _match_cache["metadata"] = response.metadata

        return response.matches
```

### API Response Changes

**Update `/api/matches` endpoint** in `app/main.py`:

```python
@app.get("/api/matches")
async def get_all_matches():
    """Fetch all matches with odds - now includes metadata"""
    matches = await get_matches()
    metadata = _match_cache.get("metadata", {})

    return {
        "matches": matches,
        "metadata": metadata  # NEW: additive, no breaking changes
    }
```

### Frontend Integration (Optional)

Frontend can display freshness indicators:

```javascript
// Display data age to users
const { matches, metadata } = await fetchMatches();

if (metadata.freshness === 'stale') {
  showWarning(`Odds from ${metadata.minutes_old} minutes ago`);
} else if (metadata.freshness === 'mock') {
  showWarning('Using sample data - live odds unavailable');
}
```

**Benefits:**
- Transparency about data quality
- Sets user expectations
- No breaking changes (metadata is optional)

### Configuration Management

**Environment Variables:**

```bash
# Production .env
SCRAPING_ENABLED=true
USE_MOCK_DATA=false  # Legacy flag, ignored if scraping enabled

# Development .env
SCRAPING_ENABLED=false  # Use mock data for local dev
USE_MOCK_DATA=true

# CI/CD .env
SCRAPING_ENABLED=false  # Use HAR replay in tests
USE_MOCK_DATA=true
```

**Backwards Compatibility:**
- If `SCRAPING_ENABLED=false`, falls back to mock data
- Existing tests continue working unchanged
- Gradual rollout possible (feature flag)

---

## 6. Error Handling & Monitoring

### Exception Hierarchy

```python
class ScrapingException(Exception):
    """Base exception for scraping errors"""
    pass

class ScrapingBlockedException(ScrapingException):
    """Raised when anti-bot detection triggers (captcha, block)"""
    pass

class ScrapingTimeoutException(ScrapingException):
    """Raised when scrape exceeds configured timeout"""
    pass

class ScrapingParseException(ScrapingException):
    """Raised when HTML structure changed (selectors not found)"""
    pass
```

### Logging Strategy

Using existing `python-json-logger` for structured logs:

```python
# Scrape start
logger.info("Scrape started", extra={
    "scrape_job_id": job.id,
    "target": "superbet_liga1",
    "user_agent": ua,
    "timeout": settings.scraping_timeout
})

# Scrape success
logger.info("Scrape completed", extra={
    "scrape_job_id": job.id,
    "duration_ms": duration,
    "matches_found": len(matches),
    "status": "success"
})

# Scrape failure
logger.error("Scrape failed", extra={
    "scrape_job_id": job.id,
    "error": str(e),
    "error_type": type(e).__name__,
    "duration_ms": duration,
    "matches_found": 0,
    "status": "failed"
})

# Fallback to cache
logger.warning("Using cached data", extra={
    "reason": "scrape_failed",
    "cache_age_minutes": age,
    "cache_freshness": "stale"
})
```

### Sentry Integration

Using existing `sentry-sdk[fastapi]==2.49.0`:

```python
# Capture scraping exceptions with context
try:
    matches = await scraper.scrape_liga1_matches()
except ScrapingException as e:
    sentry_sdk.capture_exception(e, extra={
        "scraper": "superbet",
        "job_id": job.id,
        "timeout": settings.scraping_timeout
    })
    raise
```

**Sentry Custom Metrics:**
- Scrape success rate (percentage)
- Average scrape duration (ms)
- Cache hit rate (percentage)
- Fallback usage (mock vs cached)

### Health Check Enhancements

**Update `/health` endpoint:**

```python
@app.get("/health")
async def health_check():
    """Comprehensive health check including scraping status"""

    # Existing checks
    health = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "checks": {}
    }

    # Database check (existing)
    try:
        async with get_db_session() as session:
            await session.execute(text("SELECT 1"))
        health["checks"]["database"] = "healthy"
    except Exception as e:
        health["checks"]["database"] = f"unhealthy: {str(e)}"
        health["status"] = "unhealthy"

    # NEW: Scraping health check
    try:
        scraping_health = await check_scraping_health()
        health["checks"]["scraping"] = scraping_health

        if scraping_health["status"] != "healthy":
            health["status"] = "degraded"
    except Exception as e:
        health["checks"]["scraping"] = {
            "status": "unknown",
            "error": str(e)
        }

    status_code = 200 if health["status"] == "healthy" else 503
    return JSONResponse(content=health, status_code=status_code)


async def check_scraping_health() -> dict:
    """Check scraping subsystem health"""
    repo = OddsRepository()

    last_scrape = await repo.get_last_successful_scrape()
    recent_failures = await repo.count_recent_failures(hours=1)

    # Determine health status
    if not settings.scraping_enabled:
        status = "disabled"
    elif last_scrape is None:
        status = "no_data"
    elif (datetime.utcnow() - last_scrape.completed_at).seconds > 7200:
        status = "stale"  # > 2 hours
    elif recent_failures >= 5:
        status = "degraded"  # 5+ failures in last hour
    else:
        status = "healthy"

    return {
        "enabled": settings.scraping_enabled,
        "last_successful_scrape": last_scrape.completed_at if last_scrape else None,
        "minutes_since_last_scrape": (
            (datetime.utcnow() - last_scrape.completed_at).seconds // 60
            if last_scrape else None
        ),
        "recent_failures": recent_failures,
        "status": status
    }
```

### Alerting Rules

**Sentry Alerts Configuration:**

1. **Critical: No successful scrapes in 2 hours**
   - Condition: `check_scraping_health().status == "stale"`
   - Alert: Immediate notification
   - Action: Check if Superbet.ro changed structure

2. **Warning: 5+ failures in 1 hour**
   - Condition: `recent_failures >= 5`
   - Alert: Email notification
   - Action: Review error logs, check rate limiting

3. **Info: Scraping disabled**
   - Condition: `scraping_enabled == false`
   - Alert: Daily digest
   - Action: Verify mock data is acceptable

4. **Critical: No cached data available**
   - Condition: `scraping_disabled AND cache_empty`
   - Alert: Immediate notification
   - Action: Re-enable scraping or investigate cache

---

## 7. Testing Strategy

### Test Pyramid

```
         /\
        /  \  E2E (HAR replay)
       /----\
      /      \ Integration (real DB)
     /--------\
    /          \ Unit (mocked)
   /____________\
```

### 1. Unit Tests

**File**: `tests/scrapers/test_superbet_scraper.py`

```python
@pytest.mark.asyncio
async def test_parse_match_row(sample_html):
    """Test parsing a single match row"""
    scraper = SuperbetScraper()
    match = scraper._parse_match_row(sample_html)

    assert match.home_team == "FCSB"
    assert match.away_team == "CFR Cluj"
    assert match.odds.home_win == 1.85
    assert match.odds.draw == 3.40
    assert match.odds.away_win == 4.20


@pytest.mark.asyncio
async def test_handle_invalid_odds():
    """Test handling of invalid odds data"""
    scraper = SuperbetScraper()

    invalid_html = '<div class="odd-1">0.50</div>'  # Invalid: < 1.0

    with pytest.raises(ScrapingParseException):
        scraper._parse_odds(invalid_html)


@pytest.mark.asyncio
async def test_timeout_handling(mock_playwright):
    """Test scraping timeout behavior"""
    mock_playwright.set_timeout(1)  # Force timeout

    scraper = SuperbetScraper()

    with pytest.raises(ScrapingTimeoutException):
        await scraper.scrape_liga1_matches()
```

**Test Fixtures:**

```python
@pytest.fixture
def sample_superbet_html():
    """Real HTML structure from Superbet.ro"""
    return """
    <div class="match-row">
        <span class="team-home">FCSB</span>
        <span class="team-away">CFR Cluj</span>
        <span class="kickoff">2026-01-20 18:00</span>
        <span class="odd-1">1.85</span>
        <span class="odd-x">3.40</span>
        <span class="odd-2">4.20</span>
    </div>
    """

@pytest.fixture
def mock_playwright(monkeypatch):
    """Mock Playwright browser for unit tests"""
    # Mock implementation
    pass
```

### 2. Integration Tests

**File**: `tests/integration/test_scraping_service.py`

```python
@pytest.mark.asyncio
async def test_scrape_to_database_flow(test_db):
    """Test full flow: scrape → save to DB → retrieve"""
    scraper = SuperbetScraper()
    repo = OddsRepository(test_db)
    service = ScrapingService(scraper, repo)

    # Execute full scrape
    response = await service.get_matches_with_odds()

    # Verify response
    assert len(response.matches) > 0
    assert response.metadata.data_source == "scraped"
    assert response.metadata.freshness == "fresh"

    # Verify database storage
    db_odds = await repo.get_latest_odds()
    assert len(db_odds) == len(response.matches)


@pytest.mark.asyncio
async def test_cache_fallback_logic(test_db):
    """Test fallback to cached data when scrape fails"""
    # Pre-populate cache with stale data
    repo = OddsRepository(test_db)
    await repo.save_odds([...], scraped_at=datetime.now() - timedelta(minutes=20))

    # Mock scraper to fail
    scraper = MockFailingScraper()
    service = ScrapingService(scraper, repo)

    # Should return cached data with warning
    response = await service.get_matches_with_odds()

    assert response.metadata.data_source == "cached"
    assert response.metadata.freshness == "stale"
    assert response.metadata.minutes_old == 20


@pytest.mark.asyncio
async def test_rate_limiting(test_db):
    """Test rate limiting prevents excessive scraping"""
    # Create 20 recent scrape jobs
    repo = OddsRepository(test_db)
    for i in range(20):
        await repo.create_scrape_job(status="success")

    service = ScrapingService(SuperbetScraper(), repo)

    # 21st scrape should be rate limited
    response = await service.get_matches_with_odds()

    assert response.metadata.data_source == "cached"  # Forced to use cache
```

**Test Database:**

```python
@pytest.fixture
async def test_db():
    """In-memory PostgreSQL test database"""
    # Use testing.postgresql for real Postgres in tests
    # Or asyncpg with SQLite for simpler setup
    db = await create_test_database()
    await db.execute(SCHEMA_SQL)
    yield db
    await db.close()
```

### 3. E2E Tests with HAR Replay

**File**: `tests/e2e/test_scraping_e2e.py`

**HAR Recording Setup:**

```bash
# Record real Superbet.ro session once
playwright codegen https://www.superbet.ro/sport/fotbal/romania/liga-1 \
  --save-har=tests/fixtures/superbet_liga1.har
```

**HAR Replay in Tests:**

```python
@pytest.mark.asyncio
async def test_scrape_with_har_replay():
    """E2E test using recorded HAR file"""
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context()

        # Load recorded HAR
        await context.route_from_har(
            "tests/fixtures/superbet_liga1.har",
            url="**/*",
            update=False  # Don't update HAR, just replay
        )

        page = await context.new_page()
        scraper = SuperbetScraper(page)

        # Run real scraper logic with replayed responses
        matches = await scraper.scrape_liga1_matches()

        # Verify parsing worked
        assert len(matches) > 0
        assert all(m.odds.home_win > 1.0 for m in matches)
        assert all(m.home_team in ROMANIAN_TEAMS for m in matches)

        await browser.close()


@pytest.mark.asyncio
async def test_har_replay_handles_pagination():
    """Test HAR replay with paginated results"""
    # Test that scraper handles multi-page results
    # HAR file should include both page 1 and page 2 requests
    pass
```

### 4. CI/CD Integration

**GitHub Actions Workflow** (`.github/workflows/ci.yml`):

```yaml
backend-tests:
  runs-on: ubuntu-latest

  steps:
    - uses: actions/checkout@v3

    - name: Set up Python 3.12
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        cd backend
        pip install -r requirements.txt

    - name: Install Playwright browsers
      run: |
        cd backend
        playwright install chromium
        playwright install-deps chromium

    - name: Run unit tests
      run: |
        cd backend
        pytest tests/scrapers -v --cov=app/scrapers

    - name: Run integration tests
      run: |
        cd backend
        pytest tests/integration -v --cov=app/services --cov=app/repositories

    - name: Run E2E tests with HAR replay
      run: |
        cd backend
        pytest tests/e2e -v

    - name: Upload coverage
      uses: codecov/codecov-action@v4
      with:
        files: ./backend/coverage.xml
        flags: backend-scraper

# Optional: Nightly job to update HAR file
nightly-scrape-test:
  runs-on: ubuntu-latest
  schedule:
    - cron: '0 2 * * *'  # 2 AM daily

  steps:
    - uses: actions/checkout@v3

    - name: Record fresh HAR from Superbet.ro
      run: |
        cd backend
        playwright codegen \
          https://www.superbet.ro/sport/fotbal/romania/liga-1 \
          --save-har=tests/fixtures/superbet_liga1.har

    - name: Run tests with new HAR
      run: |
        pytest tests/e2e -v

    - name: Commit updated HAR if tests pass
      if: success()
      run: |
        git config user.name "GitHub Actions"
        git config user.email "actions@github.com"
        git add tests/fixtures/superbet_liga1.har
        git commit -m "chore: update Superbet HAR file" || echo "No changes"
        git push

    - name: Alert if tests fail
      if: failure()
      uses: 8398a7/action-slack@v3
      with:
        status: failure
        text: "Superbet scraper tests failed - site structure may have changed"
```

### Test Coverage Goals

- **Unit Tests**: 90%+ coverage for scraper logic
- **Integration Tests**: 80%+ coverage for service layer
- **E2E Tests**: All critical paths (scrape, parse, save, retrieve)

### Edge Cases to Test

1. **No matches available** (off-season)
2. **Single match** (minimal data)
3. **Paginated results** (10+ matches)
4. **Odds change during scrape** (race condition)
5. **Invalid HTML structure** (site update)
6. **Network interruption mid-scrape**
7. **Database connection lost**
8. **Rate limit hit**
9. **Cached data expired**
10. **Duplicate match entries**

---

## 8. Deployment & Configuration

### Environment Configuration

**Production `.env`:**

```bash
# Scraping Configuration
SCRAPING_ENABLED=true
SCRAPING_TIMEOUT=30
SCRAPING_HEADLESS=true
SCRAPING_MAX_RETRIES=2
SCRAPING_RATE_LIMIT_PER_HOUR=20

# Database (already configured)
DB_HOST=postgres
DB_PORT=5432
DB_NAME=bets
DB_USER=bets_user
DB_PASSWORD=changeme

# Playwright Browser Path (optional)
PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# User Agents (comma-separated)
SCRAPING_USER_AGENTS="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36,Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
```

**Development `.env`:**

```bash
SCRAPING_ENABLED=false
USE_MOCK_DATA=true
SCRAPING_HEADLESS=false  # See browser for debugging
```

### Docker Configuration

**Updated `backend/Dockerfile`:**

```dockerfile
FROM python:3.12-slim

# Install system dependencies for Playwright
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    ca-certificates \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers
RUN playwright install chromium
RUN playwright install-deps chromium

# Copy application code
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

# Create non-root user for security
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

# Run application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Docker Compose Update** (`docker-compose.yml`):

```yaml
services:
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    environment:
      SCRAPING_ENABLED: ${SCRAPING_ENABLED:-true}
      SCRAPING_HEADLESS: ${SCRAPING_HEADLESS:-true}
      DB_HOST: postgres
      DB_PORT: 5432
      DB_NAME: ${DB_NAME:-bets}
      DB_USER: ${DB_USER:-bets_user}
      DB_PASSWORD: ${DB_PASSWORD:-changeme}
    depends_on:
      postgres:
        condition: service_healthy
    volumes:
      # Mount HAR files for testing
      - ./backend/tests/fixtures:/app/tests/fixtures:ro
```

### Database Migrations

**Create Migration:**

```bash
cd backend
alembic revision -m "Add scraped_odds and scrape_jobs tables"
```

**Migration File** (`alembic/versions/XXXX_add_scraping_tables.py`):

```python
"""Add scraped_odds and scrape_jobs tables

Revision ID: XXXX
Revises: YYYY
Create Date: 2026-01-18

"""
from alembic import op
import sqlalchemy as sa

def upgrade():
    # Create scrape_jobs table
    op.create_table(
        'scrape_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('started_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('completed_at', sa.DateTime()),
        sa.Column('matches_found', sa.Integer(), default=0),
        sa.Column('error_message', sa.Text()),
        sa.Column('user_agent', sa.Text()),
        sa.PrimaryKeyConstraint('id')
    )

    # Create scraped_odds table
    op.create_table(
        'scraped_odds',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=True),
        sa.Column('bookmaker', sa.String(50), server_default='superbet', nullable=False),
        sa.Column('home_win_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('draw_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('away_win_odds', sa.Numeric(5, 2), nullable=False),
        sa.Column('scraped_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('is_latest', sa.Boolean(), default=True),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('home_win_odds > 1.0', name='chk_home_odds'),
        sa.CheckConstraint('draw_odds > 1.0', name='chk_draw_odds'),
        sa.CheckConstraint('away_win_odds > 1.0', name='chk_away_odds')
    )

    # Create indexes
    op.create_index('idx_scraped_odds_match', 'scraped_odds', ['match_id', 'scraped_at'], postgresql_using='btree')
    op.create_index('idx_scraped_odds_latest', 'scraped_odds', ['match_id', 'is_latest'], postgresql_where=sa.text('is_latest = true'))
    op.create_index('idx_scraped_odds_bookmaker', 'scraped_odds', ['bookmaker'])

def downgrade():
    op.drop_table('scraped_odds')
    op.drop_table('scrape_jobs')
```

**Apply Migration:**

```bash
# Development
alembic upgrade head

# Production (via Docker)
docker-compose exec backend alembic upgrade head
```

### Resource Requirements

**Docker Image Size:**
- Base Python 3.12-slim: ~150 MB
- Playwright Chromium: ~150 MB
- Python dependencies: ~200 MB
- **Total**: ~500 MB (reasonable)

**Runtime Resources:**
- **Memory**: 512 MB baseline + 200 MB per scraping session
- **CPU**: Minimal (I/O bound, not CPU intensive)
- **Disk**: 1 GB for browser cache and HAR files
- **Network**: ~5 MB per scrape (HTML + assets)

**Recommended Container Limits:**

```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '1.0'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

### Deployment Checklist

- [ ] Run database migrations (`alembic upgrade head`)
- [ ] Set environment variables in production
- [ ] Test HAR file exists in production image
- [ ] Verify Playwright browsers installed correctly
- [ ] Run health check (`/health` endpoint)
- [ ] Monitor first scrape job in Sentry
- [ ] Verify database tables created
- [ ] Check scraping rate limit configuration
- [ ] Enable monitoring alerts
- [ ] Document rollback procedure

---

## 9. Implementation Roadmap

### Phase 1: Foundation (Week 1)

**Goal**: Database schema and basic scraping infrastructure

**Tasks:**
1. ✅ Create database schema (scraped_odds, scrape_jobs tables)
2. ✅ Write and test Alembic migration
3. ✅ Implement OddsRepository class
   - `save_odds()`
   - `get_latest_odds()`
   - `get_historical_odds()`
   - `count_recent_scrapes()`
4. ✅ Create SuperbetScraper skeleton (without stealth)
5. ✅ Write unit tests with mocked HTML parsing
6. ✅ Add configuration to `app/config.py`

**Deliverables:**
- Database tables created and tested
- Repository layer with unit tests
- Basic scraper structure (not functional yet)
- Configuration management in place

**Success Criteria:**
- Database schema passes validation
- Repository CRUD operations work
- 90%+ test coverage for repository layer

---

### Phase 2: Core Scraping (Week 2)

**Goal**: Functional Playwright scraper with HAR testing

**Tasks:**
1. ✅ Implement Playwright scraper with stealth configuration
   - Install `playwright-stealth`
   - Configure user agent rotation
   - Add realistic delays
2. ✅ Build HTML parsing logic
   - Extract team names, odds, kickoff times
   - Handle pagination
   - Validate extracted data
3. ✅ Record real HAR file from Superbet.ro
   - Use `playwright codegen` to record session
   - Save to `tests/fixtures/superbet_liga1.har`
4. ✅ Implement ScrapingService
   - Freshness logic (15-minute threshold)
   - Fallback hierarchy
   - Rate limiting
5. ✅ Write integration tests with HAR replay
6. ✅ Update `odds_harvester_adapter.py` to use new service

**Deliverables:**
- Functional Playwright scraper
- ScrapingService with caching logic
- HAR file for CI/CD testing
- Integration tests passing
- Updated adapter integration

**Success Criteria:**
- Scraper successfully extracts odds from HAR replay
- Service handles fallbacks correctly
- Integration tests pass in CI/CD
- Scraping works end-to-end locally

---

### Phase 3: Production Ready (Week 3)

**Goal**: Error handling, monitoring, and deployment

**Tasks:**
1. ✅ Implement exception hierarchy and error handling
2. ✅ Add structured logging throughout
3. ✅ Integrate Sentry for error tracking
4. ✅ Update `/health` endpoint with scraping status
5. ✅ Add Dockerfile support for Playwright
6. ✅ Configure CI/CD pipeline for scraper tests
7. ✅ Deploy to staging environment
8. ✅ Monitor first production scrapes
9. ✅ Write operational runbook

**Deliverables:**
- Production-ready error handling
- Comprehensive monitoring
- Docker image with Playwright
- CI/CD pipeline running all tests
- Staging deployment validated
- Operational documentation

**Success Criteria:**
- All tests pass in CI/CD
- Health check shows scraping status
- Sentry captures scraping errors
- Docker image builds successfully
- Staging environment operational

---

### Phase 4: Optimization & Analytics (Week 4+)

**Goal**: Performance tuning and historical analysis

**Tasks:**
1. ✅ Implement background scraping for async refresh
2. ✅ Add closing line value (CLV) calculation
   - Compare model odds vs closing odds
   - Track edge over time
3. ✅ Build historical odds dashboard (optional)
   - Odds movement charts
   - Best bookmaker comparison
4. ✅ Optimize scraping performance
   - Reduce scrape time
   - Minimize resource usage
5. ✅ Add scraping metrics to Prometheus
   - Scrape duration
   - Success rate
   - Cache hit rate
6. ✅ Implement intelligent cache invalidation
7. ✅ Add support for second bookmaker (Bet365)

**Deliverables:**
- Background scraping operational
- CLV metrics tracked
- Performance optimizations
- Prometheus metrics
- Optional: Historical odds dashboard
- Documentation for adding new bookmakers

**Success Criteria:**
- Average scrape time < 10 seconds
- Scrape success rate > 95%
- CLV calculations accurate
- Cache hit rate > 80%
- Ready to add additional bookmakers

---

### Critical Path Dependencies

```
Database Schema (Phase 1)
    ↓
OddsRepository (Phase 1)
    ↓
SuperbetScraper (Phase 2)
    ↓
ScrapingService (Phase 2)
    ↓
Integration & Testing (Phase 2)
    ↓
Production Deployment (Phase 3)
    ↓
Optimization (Phase 4)
```

**Blockers:**
- Phase 1 requires PostgreSQL database running
- Phase 2 requires Alembic migrations from improvement plan
- Phase 3 requires Docker infrastructure
- Phase 4 can start in parallel with Phase 3

---

### Success Metrics

**Scraping Performance:**
- ✅ Scrape success rate > 95%
- ✅ Average scrape time < 10 seconds
- ✅ Zero mock data usage in production (unless explicit fallback)
- ✅ Odds freshness < 15 minutes average

**System Health:**
- ✅ Database query time < 50ms (p95)
- ✅ Cache hit rate > 80%
- ✅ Memory usage < 1 GB per container
- ✅ No scraping-related downtime

**Data Quality:**
- ✅ 100% of scraped odds pass validation (> 1.0)
- ✅ Team name match rate > 99%
- ✅ Kickoff time accuracy 100%
- ✅ Historical data retention: 90 days minimum

**Monitoring:**
- ✅ All scraping errors captured in Sentry
- ✅ Health check reports scraping status
- ✅ Alerts fire within 5 minutes of issues
- ✅ 100% test coverage for critical paths

---

## 10. Future Enhancements

### Additional Bookmakers (Phase 5)

**Priority Order:**
1. **Bet365** - Largest global bookmaker, competitive odds
2. **Betano** - Popular in Romania, good UI
3. **1xBet** - Wide market coverage
4. **Unibet** - Trusted European bookmaker

**Implementation:**
- Abstract `BookmakerScraper` interface
- Each bookmaker gets own scraper class
- Odds repository supports multiple bookmakers
- Compare odds across bookmakers for best value

### Additional Markets (Phase 6)

Beyond 1X2, add support for:
- **Over/Under Goals** (2.5, 1.5, 3.5)
- **Both Teams to Score (BTTS)**
- **Double Chance** (1X, 12, X2)
- **Asian Handicap**
- **Correct Score** (selected scores)

**Model Integration:**
- Poisson model naturally predicts total goals
- Can calculate BTTS probability
- Requires extended prediction logic

### Influencer & News Scraping (Phase 7+)

**News Sources:**
- ProSport.ro (Romanian sports news)
- GSP.ro (injury reports, lineups)
- UEFA.com (official news)
- Transfermarkt (player data)

**Influencers:**
- Twitter/X: Major betting tipsters
- Telegram: Betting channels
- Reddit: r/SoccerBetting

**Use Cases:**
- Injury detection → Adjust team strength
- Lineup changes → Recalculate probabilities
- Market sentiment → Contrarian betting opportunities

### Machine Learning Integration (Phase 8+)

**Research Papers:**
- arXiv searches for "football prediction", "sports betting models"
- Implement Dixon-Coles extensions
- Neural network approaches
- Bayesian methods

**GitHub Repositories:**
- Study successful betting algorithms
- Integrate proven statistical models
- Contribute back to open source

---

## Appendix A: Configuration Reference

```python
# Complete configuration in app/config.py

class Settings(BaseSettings):
    # Existing settings...

    # Scraping Configuration
    scraping_enabled: bool = True
    scraping_timeout: int = 30
    scraping_headless: bool = True
    scraping_max_retries: int = 2
    scraping_rate_limit_per_hour: int = 20

    # Cache Configuration
    scraping_cache_ttl: int = 900  # 15 minutes
    scraping_stale_threshold: int = 3600  # 1 hour

    # Browser Configuration
    scraping_user_agents: List[str] = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
    ]

    # Playwright Configuration
    playwright_browsers_path: Optional[str] = None
    playwright_viewport_width: int = 1920
    playwright_viewport_height: int = 1080

    class Config:
        env_file = ".env"
        case_sensitive = False
```

---

## Appendix B: Database Queries

**Get Latest Odds:**
```sql
SELECT * FROM scraped_odds
WHERE is_latest = true
AND match_id = $1;
```

**Get Historical Odds Movement:**
```sql
SELECT scraped_at, home_win_odds, draw_odds, away_win_odds
FROM scraped_odds
WHERE match_id = $1
ORDER BY scraped_at DESC;
```

**Count Recent Scrapes (Rate Limiting):**
```sql
SELECT COUNT(*) FROM scrape_jobs
WHERE started_at > NOW() - INTERVAL '1 hour';
```

**Get Last Successful Scrape:**
```sql
SELECT * FROM scrape_jobs
WHERE status = 'success'
ORDER BY completed_at DESC
LIMIT 1;
```

---

## Appendix C: Error Scenarios & Responses

| Scenario | Detection | Response | User Impact |
|----------|-----------|----------|-------------|
| Network timeout | Playwright timeout | Retry once, then fallback | Use cached data |
| Site structure changed | Selector not found | Log error, return partial | Stale data warning |
| Anti-bot block | Captcha detected | Skip scrape, use cache | Temporary degradation |
| Rate limit exceeded | Job count check | Force cached data | None (transparent) |
| Database unavailable | Connection error | Use in-memory cache | Temporary, auto-recover |
| No cached data | Cache miss + scrape fail | Return mock data | Mock data warning |
| Invalid odds data | Validation failure | Skip match, continue | Partial data |
| Playwright crash | Browser crash | Log error, restart | Next scrape recovers |

---

**End of Design Document**
