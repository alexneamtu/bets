# Sports Betting Optimizer

A web application that analyzes Romanian Liga 1 football matches using Poisson distribution predictions and Expected Value (EV) calculations to identify value bets.

## Features

- **Poisson Distribution Predictions**: Statistical model to predict match outcomes
- **Expected Value Analysis**: Calculate betting edge using Kelly Criterion
- **Mock Data**: Generates realistic Romanian Liga 1 matches for testing
- **Responsive UI**: Bootstrap-based interface with real-time analysis
- **Value Detection**: Automatically identifies bets with positive expected value

## Architecture

### Backend (Python + FastAPI)
- **FastAPI** REST API with automatic OpenAPI documentation
- **Poisson Model**: Simplified implementation (production would use Dixon-Coles via penaltyblog)
- **EV Calculator**: Adapted from ev_sports_betting repository
- **Mock Data Generator**: Fallback for when scraping is not available

### Frontend (React + Vite)
- **React 18** with functional components and hooks
- **Bootstrap 5** for responsive design
- **Axios** for API communication
- **Vite** for fast development and optimized builds

## Project Structure

```
bets/
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI application
│   │   ├── adapters/
│   │   │   ├── penaltyblog_adapter.py   # Poisson predictions
│   │   │   ├── ev_calculator_adapter.py # EV & Kelly Criterion
│   │   │   └── odds_harvester_adapter.py # Scraper + mock data
│   │   └── models/
│   │       └── match.py                 # Pydantic models
│   ├── requirements.txt
│   └── venv/                            # Python virtual environment
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── MatchCard.jsx           # Match display component
│   │   │   └── ValueBadge.jsx          # EV indicator
│   │   ├── pages/
│   │   │   └── Dashboard.jsx           # Main page
│   │   ├── services/
│   │   │   └── api.js                  # Axios API client
│   │   └── App.jsx
│   └── package.json
│
├── odds-scraper/                        # Reference: OddsHarvester
├── ev-scanner/                          # Reference: ev_sports_betting
├── dixon-coles-ref/                     # Reference: Dixon-Coles implementation
└── README.md
```

## Installation & Setup

### Prerequisites
- Python 3.12+
- Node.js 22+
- npm 10+

### Backend Setup

```bash
cd backend

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start server
uvicorn app.main:app --reload

# Server runs on http://localhost:8000
# API docs available at http://localhost:8000/docs
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev

# Frontend runs on http://localhost:5173
```

## Usage

1. **Start Backend**: Open terminal, navigate to `backend/`, activate venv, run uvicorn
2. **Start Frontend**: Open another terminal, navigate to `frontend/`, run `npm run dev`
3. **Open Browser**: Navigate to http://localhost:5173
4. **View Matches**: Dashboard displays 8 mock Romanian Liga 1 matches with odds
5. **Analyze Match**: Click "Analyze" on any match to see:
   - Expected score (e.g., "2.3 - 1.0")
   - Win/Draw/Loss probabilities
   - Betting recommendation (BET/CONSIDER/SKIP)
   - Expected Value percentage
   - Suggested bet amount (using Kelly Criterion)

## API Endpoints

### GET /api/matches
Returns list of available matches with odds.

**Response:**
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

**Response:**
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

## Algorithm Details

### Poisson Model
Uses simplified Poisson distribution to calculate expected goals:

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

**Kelly Criterion** for bet sizing:
```
f = p - (q / b)
where:
  f = fraction of bankroll to bet
  p = probability of winning
  q = probability of losing (1-p)
  b = fractional odds (decimal - 1)
```

**Fractional Kelly** (0.25) is used for safety to avoid over-betting.

## Testing

### Backend Tests
```bash
# Test root endpoint
curl http://localhost:8000/

# Test matches endpoint
curl http://localhost:8000/api/matches

# Test analyze endpoint
curl -X POST http://localhost:8000/api/analyze/1
```

### Frontend Build
```bash
cd frontend
npm run build

# Production build created in dist/
```

## Verification Results

### Backend Endpoints ✓
- GET `/` - API info returned successfully
- GET `/api/matches` - 8 matches with realistic odds
- POST `/api/analyze/1` - Analysis with 67% home win probability, 74.6% EV

### Frontend ✓
- Development server running on http://localhost:5173
- Production build successful (231 KB JS, 233 KB CSS)
- All components rendering correctly

### End-to-End ✓
1. Backend API accessible and returning valid JSON
2. Frontend fetches matches from backend
3. Click "Analyze" triggers POST request
4. Analysis displayed with color-coded recommendations
5. Value badges show when EV > 5%

## Future Enhancements

### Phase 2: Live Data Integration
- [ ] Implement Playwright scraper for Superbet.ro
- [ ] Add anti-bot detection handling
- [ ] Real-time odds updates

### Phase 3: Advanced Modeling
- [ ] Replace simplified Poisson with penaltyblog Dixon-Coles model
- [ ] Collect historical match data for Liga 1
- [ ] Add time-decay weighting for recent matches
- [ ] Implement tau correction for low scores (0-0, 0-1, 1-0, 1-1)

### Phase 4: News Sentiment
- [ ] Integrate news API for injury/lineup information
- [ ] Sentiment analysis to adjust probabilities
- [ ] Social media influencer tracking

### Phase 5: Advanced Features
- [ ] Backtesting framework with historical results
- [ ] ROI tracking and performance metrics
- [ ] Multi-league support (Premier League, La Liga, etc.)
- [ ] User authentication and bet tracking
- [ ] Alerts for high-value bets

## Technologies Used

### Backend
- FastAPI 0.109.0
- Uvicorn 0.27.0
- Pydantic 2.5.3
- Pandas 2.2.0
- SciPy 1.12.0
- NumPy 1.26.3

### Frontend
- React 18.2
- Vite 7.3.1
- Bootstrap 5.3.2
- Axios 1.6.5

### Reference Implementations
- [OddsHarvester](https://github.com/jordantete/OddsHarvester) - Playwright scraping patterns
- [ev_sports_betting](https://github.com/jbram22/ev_sports_betting) - EV calculation logic
- [Dixon-Coles-Football-Predictor](https://github.com/RyanSCodes/Dixon-Coles-Football-Predictor) - Poisson model reference

## Disclaimer

This tool is for **educational purposes only**. Sports betting involves significant financial risk. The predictions are based on statistical models and do not guarantee profit. Always:

- Bet responsibly
- Never bet more than you can afford to lose
- Understand that past performance does not predict future results
- Use this tool for learning and entertainment only

## License

MIT

## Author

Built using existing open-source tools and statistical models for educational purposes.
