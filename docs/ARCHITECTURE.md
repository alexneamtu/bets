# Architecture Documentation

## System Overview

```
┌─────────────┐      HTTP/JSON      ┌──────────────┐
│   React     │ ◄──────────────────► │   FastAPI    │
│  Frontend   │                      │   Backend    │
└─────────────┘                      └──────────────┘
                                            │
                                            ├─► Poisson Adapter
                                            ├─► EV Calculator
                                            └─► Odds Scraper
```

## Backend Architecture

### Adapters Pattern

Each external dependency is wrapped in an adapter:

- **penaltyblog_adapter.py**: Poisson/Dixon-Coles predictions
- **ev_calculator_adapter.py**: Expected Value calculations
- **odds_harvester_adapter.py**: Odds scraping with mock fallback

Benefits:
- Easy to swap implementations
- Testable in isolation
- Clear separation of concerns

### Data Flow

1. **Match Request**: Frontend requests `/api/matches`
2. **Scraping**: Backend attempts Superbet.ro scraping
3. **Fallback**: If scraping fails, generate mock data
4. **Caching**: Cache matches for 5 minutes
5. **Response**: Return match list to frontend

### Analysis Flow

1. **Analyze Request**: POST `/api/analyze/{id}`
2. **Validation**: Validate match ID and odds
3. **Prediction**: Calculate Poisson probabilities
4. **EV Calculation**: Compare model vs bookmaker odds
5. **Recommendation**: Apply thresholds and Kelly Criterion
6. **Response**: Return analysis with recommendation

## Frontend Architecture

### Component Hierarchy

```
App
└── Dashboard
    ├── MatchCard (multiple)
    │   └── ValueBadge
    └── MatchCardSkeleton (loading state)
```

### State Management

- Local component state (useState) for UI interactions
- API calls via services/api.js
- No global state management (not needed for current scope)

### API Communication

- Axios for HTTP requests
- Base URL from environment variables
- Automatic error handling via interceptors

## Configuration Management

### Environment Variables

Backend (.env):
- `ENV`: development/production
- `CORS_ORIGINS`: Allowed frontend origins
- `LEAGUE_AVG_GOALS`: Statistical parameter
- `DEFAULT_BANKROLL`: Betting bankroll for calculations

Frontend (.env):
- `VITE_API_BASE_URL`: Backend API endpoint
- `VITE_ENV`: Environment name

## Security Considerations

1. **Rate Limiting**: 10 req/min for matches, 30 req/min for analysis
2. **Input Validation**: Pydantic models + custom validators
3. **Error Sanitization**: No stack traces in production
4. **CORS**: Configurable origins
5. **Type Safety**: Python type hints + mypy

## Performance Optimizations

1. **Caching**:
   - Match data cached for 5 minutes
   - Poisson calculations cached with LRU cache
2. **Single-pass algorithms**: Combined probability + scoreline calculation
3. **Lazy loading**: Frontend loads analysis on-demand

## Testing Strategy

1. **Unit Tests**: Individual functions (EV calc, Poisson)
2. **Integration Tests**: API endpoints with TestClient
3. **Component Tests**: React components with Testing Library
4. **E2E Tests**: (Future) Full user workflows with Playwright

## Future Enhancements

1. **Database**: PostgreSQL for historical match data
2. **Redis**: Enhanced caching layer
3. **WebSockets**: Real-time odds updates
4. **Authentication**: JWT-based user auth
5. **Analytics**: User bet tracking and ROI analysis
