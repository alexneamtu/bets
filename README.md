# Sports Betting Optimizer

A full-stack web application that analyzes worldwide football matches using Dixon-Coles predictions and Expected Value (EV) calculations to identify value bets. Features automated daily Telegram notifications with top betting opportunities.

## Features

- **Dixon-Coles Predictions**: Advanced statistical model for match outcome prediction
- **Worldwide Football Coverage**: Scrapes all football matches from Superbet.ro
- **Automated Value Bets**: Daily scheduled job finds bets with ≥10% edge
- **Telegram Notifications**: Receive daily value bet alerts at 9 AM (Europe/Bucharest)
- **Results Tracking**: Automatic midnight job checks results and calculates P/L
- **Expected Value Analysis**: Calculate betting edge using Kelly Criterion
- **Clerk Authentication**: Secure sign-in with JWT-protected API endpoints
- **Real-time Analysis**: Click to analyze any match instantly
- **Responsive UI**: Bootstrap-based interface optimized for all devices

## Tech Stack

### Backend
- **FastAPI** - Modern Python web framework
- **Pydantic** - Data validation and settings management
- **PyJWT** - JWT token verification for Clerk auth
- **SQLAlchemy** - Async database ORM with PostgreSQL
- **APScheduler** - Cron-based job scheduling
- **python-telegram-bot** - Telegram Bot API integration
- **Playwright** - Headless browser for web scraping
- **Prometheus** - Metrics and monitoring
- **Sentry** - Error tracking

### Frontend
- **React 18** - UI framework
- **TypeScript** - Type-safe JavaScript
- **Vite** - Fast build tool
- **Clerk** - Authentication
- **Bootstrap 5** - CSS framework
- **Axios** - HTTP client

### Infrastructure
- **Docker** - Containerization
- **Coolify** - Self-hosted deployment platform
- **GitHub Actions** - CI/CD pipeline
- **Cloudflare Tunnel** - Secure access

## Project Structure

```
bets/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI application with scheduler
│   │   ├── auth.py                 # Clerk JWT verification
│   │   ├── config.py               # Environment configuration
│   │   ├── adapters/
│   │   │   ├── penaltyblog_adapter.py    # Dixon-Coles predictions
│   │   │   ├── ev_calculator_adapter.py  # EV & Kelly Criterion
│   │   │   ├── odds_harvester_adapter.py # Match data
│   │   │   └── news_sentiment_adapter.py # LLM-powered match research
│   │   ├── models/
│   │   │   └── match.py            # Pydantic models
│   │   ├── scrapers/
│   │   │   └── superbet_scraper.py # Playwright-based scraper
│   │   ├── services/
│   │   │   ├── value_filter_service.py   # Value bet detection
│   │   │   ├── telegram_service.py       # Telegram notifications
│   │   │   └── scheduler_service.py      # APScheduler management
│   │   ├── jobs/
│   │   │   ├── daily_value_bets_job.py   # 9 AM daily job
│   │   │   └── results_checker_job.py    # Midnight results job
│   │   ├── repositories/           # Data access
│   │   └── db/
│   │       └── models.py           # SQLAlchemy models
│   ├── alembic/                    # Database migrations
│   ├── tests/                      # pytest tests
│   ├── Dockerfile
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── MatchCard.tsx       # Match display
│   │   │   ├── ValueBetCard.tsx    # Value bet display
│   │   │   ├── ValueBadge.tsx      # EV indicator
│   │   │   └── MatchCardSkeleton.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx       # Main page
│   │   │   └── ValueBets.tsx       # Value bets page
│   │   ├── services/
│   │   │   └── api.ts              # API client with auth
│   │   ├── types/
│   │   │   └── index.ts            # TypeScript types
│   │   ├── App.tsx                 # Auth guards & routing
│   │   └── main.tsx                # Entry point
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
│
├── .github/workflows/
│   └── ci.yml                      # CI/CD pipeline
├── docker-compose.yml
└── README.md
```

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 22+
- pnpm 9+
- Clerk account (for authentication)

### Backend Setup

```bash
cd backend

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your CLERK_DOMAIN

# Start server
uvicorn app.main:app --reload

# API available at http://localhost:8000
# Docs at http://localhost:8000/docs
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
pnpm install

# Configure environment
cp .env.example .env
# Edit .env with your VITE_CLERK_PUBLISHABLE_KEY

# Start development server
pnpm run dev

# Frontend available at http://localhost:5173
```

## Environment Variables

### Backend (.env)
```env
# Application
ENV=development
CLERK_DOMAIN=your-app.clerk.accounts.dev
CORS_ORIGINS=["http://localhost:5173"]
USE_MOCK_DATA=true

# Database
DB_USER=bets_user
DB_PASSWORD=bets_pass
DB_HOST=localhost
DB_PORT=5432
DB_NAME=bets_db

# Telegram Notifications
TELEGRAM_BOT_TOKEN=your-bot-token
TELEGRAM_CHAT_ID=your-chat-id

# Scheduler (Europe/Bucharest timezone)
SCHEDULER_TIMEZONE=Europe/Bucharest
DAILY_SCRAPE_HOUR=9
DAILY_SCRAPE_MINUTE=0
RESULTS_CHECK_HOUR=0
RESULTS_CHECK_MINUTE=0

# Value Betting Parameters
MIN_EDGE_THRESHOLD=0.10    # 10% minimum edge
MAX_VALUE_BETS=10          # Max bets per day
DAILY_BUDGET_RON=50.0      # Daily betting budget

# LLM for Match Research (optional)
LLM_PROVIDER=deepseek      # or anthropic
DEEPSEEK_API_KEY=your-key
ANTHROPIC_API_KEY=your-key

# Google Search API (for match research)
GOOGLE_SEARCH_API_KEY=your-key
GOOGLE_SEARCH_CX=your-cx
```

### Frontend (.env)
```env
VITE_API_BASE_URL=http://localhost:8000/api
VITE_CLERK_PUBLISHABLE_KEY=pk_test_xxx
```

## API Endpoints

All `/api/*` endpoints require authentication (Bearer token).

### GET /api/matches
Returns list of available matches with odds.

```json
{
  "matches": [
    {
      "id": 1,
      "home_team": "FCSB",
      "away_team": "CFR Cluj",
      "odds": {"1": 2.10, "X": 3.40, "2": 3.20},
      "kickoff": "2026-01-18T19:00:00Z",
      "league": "Liga 1"
    }
  ]
}
```

### GET /api/matches/value
Returns today's value bets (matches with ≥10% edge).

```json
{
  "value_bets": [
    {
      "match_id": 123,
      "home_team": "Barcelona",
      "away_team": "Real Madrid",
      "league": "La Liga",
      "kickoff": "2026-01-19T20:00:00Z",
      "best_bet": "Home",
      "odds": 2.50,
      "edge_percent": 15.2,
      "model_probability": 0.52,
      "implied_probability": 0.40,
      "stake_ron": 12.50,
      "potential_win_ron": 31.25,
      "news_summary": "Key player returning from injury",
      "key_factors": ["Home advantage", "Recent form"]
    }
  ],
  "total_matches_analyzed": 150,
  "daily_budget_ron": 50.0,
  "min_edge_threshold": 10.0
}
```

### POST /api/analyze/{match_id}
Analyzes a specific match using Dixon-Coles model and EV calculation.

```json
{
  "match_id": 1,
  "prediction": {
    "probabilities": {
      "home_win": 0.67,
      "draw": 0.18,
      "away_win": 0.15
    },
    "expected_score": "2.3 - 1.0"
  },
  "recommendation": {
    "outcome": "Home Win",
    "ev": 0.75,
    "edge_percentage": 75.0,
    "recommended_bet": 116.52,
    "advice": "BET",
    "confidence": "high"
  }
}
```

### POST /api/jobs/value-bets/trigger
Manually trigger the daily value bets job (scrape, analyze, send Telegram).

### POST /api/jobs/results-checker/trigger
Manually trigger the results checker job.

### GET /health
Health check endpoint (no auth required).

## Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

The frontend is served via nginx on port 80, which proxies `/api/*` requests to the backend.

## CI/CD Pipeline

GitHub Actions runs on every push to `main`:

- **backend-tests**: mypy, pytest, black, ruff
- **frontend-tests**: eslint, vitest, build
- **security-scan**: bandit, pnpm audit, trivy

Deployment is handled automatically by Coolify via GitHub webhooks.

## Testing

### Backend
```bash
cd backend
pytest --cov=app
```

### Frontend
```bash
cd frontend
pnpm test
```

## Algorithm Details

### Dixon-Coles Model
Advanced Poisson-based model that calculates expected goals using team strength parameters:

```
λ_home = League_Avg × Home_Advantage × Home_Attack × Away_Defense
λ_away = League_Avg × Away_Attack × Home_Defense
```

The Dixon-Coles correction adjusts for the underestimation of draws and low-scoring games in standard Poisson models.

**Parameters:**
- League Average Goals: 2.7 per match
- Home Advantage: 1.3x multiplier
- Team Strength: Attack and defense ratings (0.8 - 1.2)

### Expected Value Calculation

```
EV = (Win_Amount × Win_Probability) - (Bet_Size × Loss_Probability)
```

### Kelly Criterion
Optimal bet sizing with fractional Kelly (0.25) for safety:

```
f = p - (q / b)
where:
  f = fraction of bankroll to bet
  p = probability of winning
  q = probability of losing (1-p)
  b = fractional odds (decimal - 1)
```

## Roadmap

- [x] Dixon-Coles prediction model
- [x] EV and Kelly Criterion calculations
- [x] React TypeScript frontend
- [x] Clerk authentication
- [x] Docker containerization
- [x] CI/CD pipeline
- [x] Coolify deployment
- [x] PostgreSQL persistence with Alembic migrations
- [x] Live Superbet.ro scraping (Playwright)
- [x] Multi-league/worldwide football support
- [x] Automated daily value bets (APScheduler)
- [x] Telegram notifications
- [x] Results tracking and P/L calculation
- [x] LLM-powered match research (DeepSeek/Anthropic)
- [ ] Historical performance analytics dashboard
- [ ] Bankroll management tracking
- [ ] Multiple bookmaker odds comparison

## Disclaimer

This tool is for **educational purposes only**. Sports betting involves significant financial risk. The predictions are based on statistical models and do not guarantee profit.

- Bet responsibly
- Never bet more than you can afford to lose
- Past performance does not predict future results

## License

MIT
