# Comprehensive Code Review Prompt

Use this prompt to conduct a thorough code review of the sports betting prediction application.

---

## Project Overview

This is a sports betting value prediction application with:
- **Backend**: FastAPI + PostgreSQL + APScheduler
- **Frontend**: React + TypeScript + Vite
- **Core Feature**: Dixon-Coles/Poisson model predictions enhanced with LLM research

---

## Code Review Instructions

Please conduct a comprehensive review of this sports betting prediction application covering the following areas:

### 1. Architecture & Code Quality

**Backend (`/backend`)**
- Review the API structure in `app/main.py` - are endpoints RESTful and well-organized?
- Evaluate the service layer separation (adapters, services, repositories, jobs)
- Check for proper async/await usage throughout
- Review error handling patterns - are errors caught, logged, and returned appropriately?
- Assess database models in `app/db/models.py` - proper relationships, indexes, constraints?
- Review the job scheduling logic in `app/jobs/` - are jobs idempotent and failure-resistant?

**Frontend (`/frontend`)**
- Review component structure - proper separation of concerns?
- Evaluate state management (Context API usage)
- Check for proper TypeScript typing
- Review API service layer in `src/services/api.ts`
- Assess error handling and loading states

**Cross-cutting Concerns**
- Security: Authentication (Clerk), input validation, SQL injection prevention
- Performance: N+1 queries, unnecessary re-renders, caching effectiveness
- Logging: Appropriate log levels, structured logging, traceability

### 2. User Experience (UX) Review

**User Interface**
- Is the UI intuitive for viewing betting recommendations?
- Are odds, probabilities, and edges displayed clearly?
- Is the color coding/visual hierarchy effective for quick scanning?
- Are loading states and error messages user-friendly?
- Is the mobile experience acceptable?

**Information Architecture**
- Is the most important information (today's picks) prominently displayed?
- Can users easily find historical results and accuracy metrics?
- Is the settings/configuration accessible but not intrusive?

**Accessibility**
- Color contrast for colorblind users
- Screen reader compatibility
- Keyboard navigation support

### 3. User Flows Analysis

Review these critical user flows for completeness and usability:

**Flow 1: Daily Pick Consumption**
```
User opens app → Sees today's value bets → Reviews pick details →
Understands recommendation → Places bet externally
```
- Is the daily picks view the default/home view?
- Are picks sorted by value (edge) or time?
- Is there enough context for each pick (league, kickoff time, odds)?

**Flow 2: Manual Data Refresh**
```
User triggers scraper → Sees progress → Gets updated matches →
Value bets recalculated → New picks displayed
```
- Is the refresh button discoverable?
- Is progress feedback adequate?
- What happens on scraper failure?

**Flow 3: Results Tracking**
```
Match finishes → Results fetched automatically →
Pick marked won/lost → Accuracy updated → User sees outcome
```
- Can users see historical accuracy?
- Is profit/loss tracking visible?
- Are pending vs settled picks clearly distinguished?

**Flow 4: Settings Configuration**
```
User adjusts stake → User adjusts edge threshold →
Picks recalculated → Changes persisted
```
- Are settings changes immediately reflected?
- Are defaults sensible for new users?

### 4. Feature Coherence Review

**Core Value Proposition**
- Does the app clearly communicate what makes a "value bet"?
- Is the edge percentage explained to users?
- Is the model's accuracy/track record visible?

**Feature Completeness**
- [ ] View today's recommended bets
- [ ] See model probability vs bookmaker odds
- [ ] Track historical accuracy
- [ ] Configure stake amounts
- [ ] Manual refresh of match data
- [ ] Automatic results checking
- [ ] Telegram notifications
- [ ] Tennis support (in addition to football)

**Missing/Incomplete Features**
- Is bankroll management implemented?
- Can users filter by sport/league?
- Is there a way to mark bets as "placed" vs "skipped"?
- Can users see why a particular bet was recommended (key factors)?

### 5. Data Flow & Consistency

**Match Data Pipeline**
```
Superbet Scraper → Match Cache → Value Filter → Daily Picks → UI
                      ↓
              Fallback Sources (TheSportsDB, ESPN)
```
- Is the fallback chain working correctly?
- Are match IDs consistent across sources?
- Is stale data handled appropriately?

**Results Pipeline**
```
Match Finishes → Results Checker Job → Fetch Score →
Update Pick Outcome → Calculate Profit
```
- Are all picks eventually settled?
- What happens if results can't be fetched?

### 6. Specific Code Areas to Review

**High Priority**
- `app/services/value_filter_service.py` - Core betting logic
- `app/adapters/dixon_coles_adapter.py` - Prediction model
- `app/jobs/daily_value_bets_job.py` - Daily automation
- `app/jobs/results_checker_job.py` - Results settlement

**Medium Priority**
- `app/adapters/sofascore_adapter.py` - Data fetching with fallbacks
- `app/adapters/news_sentiment_adapter.py` - LLM research integration
- `frontend/src/components/` - UI components

**Configuration Review**
- `app/config.py` - Are all settings documented?
- `.env.example` - Are all required variables listed?

### 7. Testing & Reliability

- Are critical paths covered by tests?
- Are edge cases handled (no matches, API failures, etc.)?
- Is there monitoring/alerting for job failures?
- Can the system recover from database connection issues?

### 8. Documentation Review

- Is there a README with setup instructions?
- Are API endpoints documented?
- Is the prediction model explained?
- Are configuration options documented?

---

## Output Format

Please structure your review as:

### Critical Issues (Must Fix)
- Issue description with file path and line number
- Impact assessment
- Suggested fix

### Important Issues (Should Fix)
- Issue description with file path and line number
- Impact assessment
- Suggested fix

### Suggestions (Nice to Have)
- Improvement opportunity
- Rationale

### UX Findings
- User flow issues
- Missing feedback
- Accessibility concerns

### Feature Gaps
- Missing functionality that would improve the product
- Inconsistencies in existing features

### What's Working Well
- Highlight good patterns and implementations

---

## Questions to Answer

1. Can a new user understand what this app does within 30 seconds?
2. Is the value betting concept explained adequately?
3. Would you trust this app with real money decisions?
4. What's the most confusing part of the current UX?
5. What's the biggest technical debt item?
6. What feature would have the highest impact if added?
