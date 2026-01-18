# Sports Betting Optimizer

A full-stack web application that analyzes Romanian Liga 1 football matches using Poisson distribution predictions and Expected Value (EV) calculations to identify value bets.

## Features

- **Poisson Distribution Predictions**: Statistical model to predict match outcomes
- **Expected Value Analysis**: Calculate betting edge using Kelly Criterion
- **Clerk Authentication**: Secure sign-in with JWT-protected API endpoints
- **Real-time Analysis**: Click to analyze any match instantly
- **Value Detection**: Automatically identifies bets with positive expected value
- **Responsive UI**: Bootstrap-based interface optimized for all devices

## Tech Stack

### Backend
- **FastAPI** - Modern Python web framework
- **Pydantic** - Data validation and settings management
- **PyJWT** - JWT token verification for Clerk auth
- **SQLAlchemy** - Database ORM (prepared for PostgreSQL)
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
│   │   ├── main.py                 # FastAPI application
│   │   ├── auth.py                 # Clerk JWT verification
│   │   ├── config.py               # Environment configuration
│   │   ├── adapters/
│   │   │   ├── penaltyblog_adapter.py    # Poisson predictions
│   │   │   ├── ev_calculator_adapter.py  # EV & Kelly Criterion
│   │   │   └── odds_harvester_adapter.py # Match data
│   │   ├── models/
│   │   │   └── match.py            # Pydantic models
│   │   ├── scrapers/               # Superbet scraper
│   │   ├── services/               # Business logic
│   │   └── repositories/           # Data access
│   ├── tests/                      # pytest tests
│   ├── Dockerfile
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── MatchCard.tsx       # Match display
│   │   │   ├── ValueBadge.tsx      # EV indicator
│   │   │   └── MatchCardSkeleton.tsx
│   │   ├── pages/
│   │   │   └── Dashboard.tsx       # Main page
│   │   ├── services/
│   │   │   └── api.ts              # API client with auth
│   │   ├── types/
│   │   │   └── index.ts            # TypeScript types
│   │   ├── App.tsx                 # Auth guards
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
ENV=development
CLERK_DOMAIN=your-app.clerk.accounts.dev
CORS_ORIGINS=http://localhost:5173
USE_MOCK_DATA=true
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

### POST /api/analyze/{match_id}
Analyzes a specific match using Poisson model and EV calculation.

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

### Poisson Model
Calculates expected goals using:

```
λ_home = League_Avg × Home_Advantage × Home_Attack × Away_Defense
λ_away = League_Avg × Away_Attack × Home_Defense
```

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

- [x] Poisson prediction model
- [x] EV and Kelly Criterion calculations
- [x] React TypeScript frontend
- [x] Clerk authentication
- [x] Docker containerization
- [x] CI/CD pipeline
- [x] Coolify deployment
- [ ] PostgreSQL persistence
- [ ] Live Superbet.ro scraping
- [ ] Dixon-Coles model integration
- [ ] Historical data analysis
- [ ] Multi-league support

## Disclaimer

This tool is for **educational purposes only**. Sports betting involves significant financial risk. The predictions are based on statistical models and do not guarantee profit.

- Bet responsibly
- Never bet more than you can afford to lose
- Past performance does not predict future results

## License

MIT
