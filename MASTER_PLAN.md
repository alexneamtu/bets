# Sports Betting Optimizer - Master Plan & Research

## Executive Summary

This application analyzes daily sports odds and suggests optimal bets by combining:
1. **Statistical Models** (Poisson Distribution/Dixon-Coles)
2. **Team Performance Analysis** (Form, Goals, Defense metrics)
3. **News Sentiment Analysis** (Injuries, morale, lineup changes)
4. **Social Sentiment** (Influencer opinions, public betting trends)
5. **Value Detection** (Expected Value calculations)

---

## 1. Academic Research Foundation

### 1.1 Dixon-Coles Model (1997)
**Paper**: "Modelling Association Football Scores and Inefficiencies in the Football Betting Market"

**Key Concepts**:
- Uses Poisson distribution to model goal-scoring events
- Incorporates team attack strength (α) and defense strength (β)
- Applies time-decay for weighting recent matches more heavily
- Includes dependency correction for low-scoring games (0-0, 1-0, 0-1, 1-1)

**Formula**:
```
P(Home = x, Away = y) = τ(x,y) × Poisson(x; λ_home) × Poisson(y; λ_away)

Where:
- λ_home = α_home × β_away × γ (home advantage)
- λ_away = α_away × β_home
- τ(x,y) = dependency correction factor for low scores
```

### 1.2 Maher Model (1982)
**Simpler Poisson Approach**:
- Assumes goals scored by each team are independent Poisson processes
- λ = (Team Attack Strength) × (Opponent Defense Weakness) × (Home/Away Factor)

### 1.3 Elo Rating System
**Application to Football**:
- Track team strength over time with a single number
- Update after each match based on result vs expectation
- Formula:
```
New_Rating = Old_Rating + K × (Actual_Score - Expected_Score)

Where:
- K = sensitivity factor (typically 20-40)
- Expected_Score = 1 / (1 + 10^((Opponent_Rating - Team_Rating)/400))
```

### 1.4 Machine Learning Approaches
**Random Forest / XGBoost**:
- Features: Goals scored/conceded, recent form, head-to-head, rest days, home/away
- Target: Match outcome (1, X, 2)
- Advantage: Captures non-linear relationships
- Disadvantage: Requires large historical dataset (2000+ matches)

**Neural Networks**:
- LSTM for time-series prediction
- Requires even more data and computational power
- **Decision**: Too complex for V1; stick with Poisson

---

## 2. Value Betting Theory

### 2.1 Expected Value (EV)
**Definition**:
```
EV = (Probability of Winning × Decimal Odds) - 1

If EV > 0: Bet has positive expected value (mathematically profitable)
If EV < 0: Bet is losing proposition
```

**Example**:
- Our model: Home Win = 60% (0.60)
- Bookmaker Odds: 2.00 (implies 50%)
- EV = (0.60 × 2.00) - 1 = 0.20 (20% edge!)

### 2.2 Kelly Criterion (Optimal Bet Sizing)
**Formula**:
```
f* = (bp - q) / b

Where:
- f* = fraction of bankroll to bet
- b = decimal odds - 1
- p = probability of winning
- q = probability of losing (1 - p)
```

**Safety**: Use fractional Kelly (1/4 or 1/2 Kelly) to reduce variance

---

## 3. Social Sentiment & Influencer Analysis

### 3.1 "Fade the Public" Strategy
**Theory**: Public bettors are often wrong
- Track betting percentages (% of bets on each side)
- When >70% of public is on one side, odds move
- Sharp money often takes the other side

### 3.2 Influencer Signals
**Sources to Monitor**:
- Twitter/X: @BettingExpert, @FootySuperTips
- Reddit: r/SoccerBetting
- Tipster platforms: Betfair Community, OLBG

**Sentiment Score Calculation**:
```
Sentiment = (Positive_Mentions - Negative_Mentions) / Total_Mentions

Adjust Confidence:
- High positive sentiment + our model agrees: +10% confidence
- High sentiment but we disagree (contrarian): Flag as "risky"
```

---

## 4. News & Team State Analysis

### 4.1 Key Factors to Track
1. **Injuries**: Missing key players (especially strikers/defenders)
2. **Suspensions**: Red cards from previous match
3. **Fatigue**: Matches in last 3 days (especially midweek European games)
4. **Motivation**: Must-win situations, relegation battles
5. **Managerial Changes**: New coach "bounce" effect (first 5 games)

### 4.2 Impact Quantification
**Injury Impact**:
- Star Player Missing: -0.3 to -0.5 expected goals
- Key Defender Missing: +0.2 to +0.4 goals conceded

**Rest Days**:
- <3 days rest: -15% performance
- >7 days rest: +5% performance

### 4.3 News Sources
- **FlashScore**: Injury news, lineups
- **TeamForm**: Recent results, streaks
- **Google News API**: Real-time breaking news

---

## 5. Data Sources & Scraping Strategy

### 5.1 Odds Data
**Target Sites**:
1. **Superbet.ro** (Primary - Romanian market)
   - URL Pattern: `https://www.superbet.ro/pariuri-sportive/fotbal/`
   - Method: Playwright (handles JavaScript rendering)
   - Data: 1X2 odds, Over/Under, BTTS

2. **Casa Pariurilor** (Backup)
   - API Endpoint (discovered via DevTools): Check Network tab for JSON responses

3. **OddsPortal** (Aggregator for comparison)
   - Shows best market odds across all bookies

**Scraping Approach**:
```python
async with async_playwright() as p:
    browser = await p.chromium.launch(headless=True)
    page = await browser.new_page()
    await page.goto("https://superbet.ro/...")

    # Wait for odds to load
    await page.wait_for_selector(".match-odds")

    # Extract data
    matches = await page.query_selector_all(".match-row")
```

### 5.2 Stats Data
**FlashScore.com**:
- Team stats: Goals scored/conceded per game
- Form: Last 5 matches (W/D/L)
- Head-to-head history

**Alternative**: Football-Data.co.uk (CSV downloads)

### 5.3 News Data
**Google News Search**:
```python
query = f"{home_team} vs {away_team} injuries lineup news"
# Use SERP API or web search tool
```

**Keyword Extraction**:
- Negative: "injured", "suspended", "out", "doubt"
- Positive: "returns", "fit", "starting", "back"

---

## 6. System Architecture

### 6.1 Technology Stack

**Backend**:
- **Framework**: FastAPI (Python)
  - Fast, async-capable
  - Auto-generated OpenAPI docs
  - Type hints for reliability

- **Dependencies**:
  ```
  fastapi==0.109.0
  uvicorn==0.27.0
  playwright==1.40.0
  beautifulsoup4==4.12.3
  pandas==2.2.0
  scipy==1.12.0 (for Poisson distribution)
  scikit-learn==1.4.0 (for ML features in V2)
  httpx==0.26.0 (async HTTP client)
  ```

**Frontend**:
- **Framework**: React 18 + Vite
- **UI Library**: Bootstrap 5 / Material-UI
- **Charts**: Recharts or Chart.js (for probability distributions)
- **State**: React Query (for API caching)

**Database** (Phase 2):
- PostgreSQL for historical match data
- Redis for caching odds/predictions

### 6.2 Project Structure
```
bets/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry
│   │   ├── models/
│   │   │   ├── match.py         # Match data model
│   │   │   ├── odds.py          # Odds data model
│   │   │   └── prediction.py   # Prediction result model
│   │   ├── scrapers/
│   │   │   ├── superbet.py      # Superbet scraper
│   │   │   ├── flashscore.py   # Stats scraper
│   │   │   └── news.py         # News sentiment scraper
│   │   ├── algorithms/
│   │   │   ├── poisson.py       # Poisson probability engine
│   │   │   ├── elo.py          # Elo rating system
│   │   │   └── value.py        # EV calculator
│   │   └── utils/
│   │       ├── mock_data.py     # Mock generator (for testing)
│   │       └── sentiment.py    # Sentiment analyzer
│   ├── requirements.txt
│   └── README.md
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── MatchCard.jsx    # Single match display
│   │   │   ├── OddsTable.jsx    # Odds comparison
│   │   │   ├── ValueBadge.jsx   # +EV indicator
│   │   │   └── ProbChart.jsx    # Probability visualization
│   │   ├── pages/
│   │   │   ├── Dashboard.jsx    # Main page
│   │   │   └── Analysis.jsx    # Detailed match analysis
│   │   ├── services/
│   │   │   └── api.js          # API client
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
│
├── MASTER_PLAN.md (this file)
├── ALGORITHM_DETAILS.md
└── README.md
```

---

## 7. Implementation Phases

### Phase 1: Foundation (MVP)
**Goal**: Working prototype with mock data

**Tasks**:
1. ✅ Setup project structure
2. ✅ Implement Poisson probability engine
3. ✅ Create mock data generator (realistic teams/odds)
4. ✅ Build FastAPI endpoints:
   - `GET /api/matches` - List today's matches
   - `POST /api/analyze/{match_id}` - Get prediction
5. ✅ Build React dashboard
6. ✅ Display odds, xG, value bets

**Deliverable**: Functional app with simulated data

---

### Phase 2: Live Data Integration
**Goal**: Real odds and stats

**Tasks**:
1. Implement Superbet scraper with Playwright
2. Implement FlashScore stats scraper
3. Add news sentiment module
4. Add error handling (fallback to mock if scraper fails)
5. Add caching (Redis) to avoid excessive scraping

**Deliverable**: App pulling real market data

---

### Phase 3: Intelligence Layer
**Goal**: Advanced predictions

**Tasks**:
1. Implement Dixon-Coles full model (with dependency correction)
2. Add Elo rating tracking
3. Integrate news sentiment into confidence scoring
4. Add influencer sentiment tracking (Twitter API / Reddit scraping)
5. Implement Kelly Criterion for bet sizing

**Deliverable**: Professional-grade betting tool

---

### Phase 4: Production Features
**Goal**: Scalable, user-ready app

**Tasks**:
1. PostgreSQL database for historical tracking
2. User accounts & bankroll tracking
3. Bet history & performance analytics
4. Email/SMS alerts for high-value opportunities
5. Mobile-responsive UI
6. Backtesting module (simulate strategy on historical data)

---

## 8. Algorithm Implementation Details

### 8.1 Poisson Probability Calculation

**Step 1: Calculate Expected Goals (λ)**
```python
def calculate_lambda(team_attack, opponent_defense, home_advantage=1.3):
    """
    team_attack: Goals scored per game (season average)
    opponent_defense: Goals conceded per game by opponent
    home_advantage: Multiplier for home team (typically 1.2-1.4)
    """
    league_avg_goals = 2.7  # Typical for major leagues

    attack_strength = team_attack / league_avg_goals
    defense_weakness = opponent_defense / league_avg_goals

    lambda_value = attack_strength * defense_weakness * home_advantage
    return lambda_value
```

**Step 2: Calculate Score Probabilities**
```python
from scipy.stats import poisson

def calculate_score_probability(home_lambda, away_lambda, max_goals=5):
    """
    Returns matrix of probabilities for each scoreline
    """
    prob_matrix = []

    for home_goals in range(max_goals + 1):
        for away_goals in range(max_goals + 1):
            prob_home = poisson.pmf(home_goals, home_lambda)
            prob_away = poisson.pmf(away_goals, away_lambda)
            prob_scoreline = prob_home * prob_away

            prob_matrix.append({
                'score': f"{home_goals}-{away_goals}",
                'probability': prob_scoreline
            })

    return prob_matrix
```

**Step 3: Aggregate into 1X2 Probabilities**
```python
def calculate_1x2_probabilities(prob_matrix):
    """
    Sum scoreline probabilities into Match Result probabilities
    """
    prob_home_win = sum(p['probability'] for p in prob_matrix
                        if int(p['score'].split('-')[0]) > int(p['score'].split('-')[1]))

    prob_draw = sum(p['probability'] for p in prob_matrix
                   if p['score'].split('-')[0] == p['score'].split('-')[1])

    prob_away_win = sum(p['probability'] for p in prob_matrix
                        if int(p['score'].split('-')[0]) < int(p['score'].split('-')[1]))

    return {
        'home_win': prob_home_win,
        'draw': prob_draw,
        'away_win': prob_away_win
    }
```

### 8.2 Value Detection
```python
def calculate_value(model_probability, bookmaker_odds):
    """
    Returns EV and recommendation
    """
    ev = (model_probability * bookmaker_odds) - 1

    # Require at least 5% edge to account for model uncertainty
    threshold = 0.05

    if ev > threshold:
        return {
            'recommendation': 'BET',
            'ev': ev,
            'edge_percentage': ev * 100,
            'confidence': 'high' if ev > 0.15 else 'medium'
        }
    else:
        return {
            'recommendation': 'SKIP',
            'ev': ev,
            'edge_percentage': ev * 100,
            'confidence': 'low'
        }
```

### 8.3 Sentiment Scoring
```python
def analyze_news_sentiment(news_articles):
    """
    Simple keyword-based sentiment
    """
    negative_keywords = ['injured', 'out', 'doubt', 'suspended', 'ruled out', 'miss']
    positive_keywords = ['returns', 'fit', 'back', 'available', 'starts']

    sentiment_score = 0

    for article in news_articles:
        text = article['title'].lower() + ' ' + article['snippet'].lower()

        for keyword in negative_keywords:
            sentiment_score -= text.count(keyword)

        for keyword in positive_keywords:
            sentiment_score += text.count(keyword)

    # Normalize to -1 to +1
    normalized = max(-1, min(1, sentiment_score / 10))

    return {
        'score': normalized,
        'adjustment': normalized * 0.1,  # Adjust xG by up to ±10%
        'interpretation': 'positive' if normalized > 0.3 else 'negative' if normalized < -0.3 else 'neutral'
    }
```

---

## 9. Success Metrics

### 9.1 Model Accuracy
- **Calibration**: Do 60% predictions win 60% of the time?
- **ROI**: Return on investment if betting £10 on every "+EV" bet
- **Brier Score**: Measure of prediction accuracy (lower is better)

### 9.2 Operational Metrics
- **Scraper Uptime**: % of time scrapers successfully fetch odds
- **Latency**: Time from odds update to prediction (<5 seconds)
- **Daily Opportunities**: Number of +EV bets found per day

---

## 10. Risk & Limitations

### 10.1 Technical Risks
- **Scraper Blocking**: Superbet may block our IP
  - *Mitigation*: Rotate user agents, use proxies, fallback to manual input
- **Data Quality**: Incomplete stats or outdated news
  - *Mitigation*: Multiple data sources, validation checks
- **Model Overfitting**: Works on past data, fails on new matches
  - *Mitigation*: Regular backtesting, parameter tuning

### 10.2 Gambling Risks
- **Variance**: Even +EV bets lose in short term
  - *Mitigation*: Bankroll management (never bet >2% per match)
- **Odds Movement**: Odds change after our analysis
  - *Mitigation*: Real-time monitoring, alerts for line changes
- **Bookmaker Limits**: Winning accounts get restricted
  - *Mitigation*: Diversify across multiple bookies

---

## 11. Future Enhancements

### 11.1 Advanced Models
- **Neural Networks**: LSTM for time-series prediction
- **Ensemble Methods**: Combine Poisson + Elo + ML for consensus
- **Live Betting**: In-play odds arbitrage

### 11.2 Additional Sports
- Basketball (higher scoring, different distribution)
- Tennis (Elo works great, 1v1)
- Ice Hockey (similar to football)

### 11.3 Automation
- **Auto-betting**: Place bets via API when criteria met
- **Telegram Bot**: Get alerts on phone
- **Portfolio Optimization**: Balance bets across multiple matches

---

## 12. References & Resources

### Academic Papers
1. Dixon, M. & Coles, S. (1997). "Modelling Association Football Scores and Inefficiencies in the Football Betting Market"
2. Maher, M. (1982). "Modelling Association Football Scores"
3. Rue, H. & Salvesen, O. (2000). "Prediction and Retrospective Analysis of Soccer Matches in a League"

### GitHub Repositories
1. `soccer-predict` - ML models for football prediction
2. `football-data-analysis` - Historical data analysis
3. `betting-strategy-and-model-validation` - Backtesting frameworks

### Websites
- BettingExpert.com - Tipster community
- Football-Data.co.uk - Free historical CSV data
- OddsPortal.com - Odds comparison & closing lines
- SmartBettingClub.com - Value betting tutorials

### Books
- "Trading Bases" by Joe Peta - Applying analytics to betting
- "The Signal and the Noise" by Nate Silver - Prediction theory

---

## Conclusion

This system combines statistical rigor (Poisson/Dixon-Coles), real-time data (scraping), and behavioral insights (sentiment analysis) to identify value bets with a mathematical edge.

**Key Philosophy**: We are not predicting winners; we are finding mispriced probabilities.

If our model says a team has a 40% chance to win, we're not claiming they *will* win. We're saying that if the bookmaker offers odds implying 30%, we have an edge. Over hundreds of bets, this edge compounds into profit.

**Next Step**: Begin Phase 1 implementation.