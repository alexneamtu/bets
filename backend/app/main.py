import asyncio
import time
import traceback
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Dict, Optional, cast

import sentry_sdk
from cachetools import TTLCache
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram
from prometheus_fastapi_instrumentator import Instrumentator
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.adapters.ev_calculator_adapter import calculate_ev_and_kelly
from app.adapters.news_sentiment_adapter import fetch_match_research
from app.adapters.odds_harvester_adapter import get_matches
from app.adapters.penaltyblog_adapter import predict_match
from app.auth import get_current_user
from app.config import settings
from app.db.session import get_session
from app.jobs import (
    schedule_daily_value_bets_job,
    schedule_match_refresh_job,
    schedule_results_checker_job,
)
from app.jobs.results_checker_job import fetch_match_result, fetch_tennis_result
from app.logging_config import setup_logging
from app.middleware.validation import ValidationMiddleware
from app.models.match import (
    AnalysisResponse,
    Match,
    MatchesResponse,
    MatchResearch,
    MatchResult,
    Prediction,
    Recommendation,
    Sentiment,
    TennisValueBetResponse,
    TicketRecommendation,
    TicketSelection,
    ValueBetResponse,
    ValueBetsResponse,
)
from app.services.scheduler_service import shutdown_scheduler, start_scheduler
from app.services.tennis_value_service import find_tennis_value_bets
from app.services.value_filter_service import calculate_potential_win, find_value_bets

# Setup structured logging
logger = setup_logging(settings.log_level)

# Setup Sentry
if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.env,
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        integrations=[
            FastApiIntegration(),
            SqlalchemyIntegration(),
        ],
        before_send=lambda event, hint: event if settings.env == "production" else None,
    )


# Lifespan context manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown."""
    # Startup
    logger.info("Starting application...")

    # Start scheduler and register jobs
    schedule_daily_value_bets_job()
    schedule_match_refresh_job()
    schedule_results_checker_job()
    start_scheduler()

    yield

    # Shutdown
    logger.info("Shutting down application...")
    shutdown_scheduler()


# Module-level cache for match lookup with TTL and size limit
# TTL=900 (15 min), maxsize=500 matches
_matches_by_id: TTLCache[int, Match] = TTLCache(maxsize=500, ttl=900)
_matches_cache_lock = asyncio.Lock()
_cache_last_populated: float = 0


async def get_match_by_id(match_id: int) -> Match:
    """Get single match efficiently without fetching all matches if cached."""
    global _cache_last_populated

    # Check in-memory cache first (read without lock is safe for TTLCache)
    try:
        return _matches_by_id[match_id]
    except KeyError:
        pass

    # Fetch all and populate cache with lock to prevent race conditions
    async with _matches_cache_lock:
        # Double-check after acquiring lock
        try:
            return _matches_by_id[match_id]
        except KeyError:
            pass

        # Avoid re-fetching too frequently (minimum 60 seconds between full fetches)
        now = time.time()
        if now - _cache_last_populated < 60:
            raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

        matches = await get_matches()
        _matches_by_id.clear()
        for match in matches:
            _matches_by_id[match.id] = match
        _cache_last_populated = now

    if match_id not in _matches_by_id:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

    return _matches_by_id[match_id]


limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Sports Betting Optimizer API",
    lifespan=lifespan,
    description="""
    API for analyzing sports matches using statistical predictions
    and Expected Value calculations.

    ## Features

    * **Match Odds**: Get current betting odds for football and tennis matches worldwide
    * **Statistical Analysis**: Poisson-based outcome predictions
    * **Value Detection**: Identify positive expected value (+EV) bets
    * **Kelly Criterion**: Optimal bet sizing recommendations

    ## Authentication

    Clerk JWT authentication required. Include Bearer token in Authorization header.

    ## Rate Limits

    * `/api/matches`: 10 requests/minute
    * `/api/analyze`: 30 requests/minute
    """,
    version="1.0.0",
    contact={
        "name": "API Support",
        "url": "https://github.com/alexneamtu/bets",
        "email": "support@example.com",
    },
    license_info={
        "name": "MIT",
    },
)


def custom_openapi() -> Dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    # Add examples to schema
    if "/api/analyze/{match_id}" in openapi_schema["paths"]:
        openapi_schema["paths"]["/api/analyze/{match_id}"]["post"]["responses"]["200"]["content"][
            "application/json"
        ]["example"] = {
            "match_id": 1,
            "prediction": {
                "probabilities": {"home_win": 0.67, "draw": 0.18, "away_win": 0.15},
                "expected_score": "2.3 - 1.0",
                "expected_home_goals": 2.3,
                "expected_away_goals": 1.0,
                "most_likely_score": "2-1",
                "most_likely_score_probability": 12.5,
            },
            "sentiment": {"score": 0.0, "interpretation": "neutral"},
            "recommendation": {
                "outcome": "Home Win",
                "ev": 0.75,
                "edge_percentage": 75.0,
                "recommended_bet": 116.52,
                "advice": "BET",
                "confidence": "high",
            },
        }

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi  # type: ignore

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore

# Prometheus Instrumentation
instrumentator = Instrumentator(
    should_group_status_codes=False,
    should_ignore_untemplated=True,
    should_instrument_requests_inprogress=True,
    excluded_handlers=["/metrics", "/health"],
    env_var_name="ENABLE_METRICS",
    inprogress_name="http_requests_inprogress",
    inprogress_labels=True,
)

# Custom Metrics
prediction_requests = Counter(
    "prediction_requests_total",
    "Total number of prediction requests",
    ["outcome", "recommendation"],
)

prediction_latency = Histogram(
    "prediction_latency_seconds",
    "Prediction processing latency",
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.5, 5.0],
)

# Instrument FastAPI
instrumentator.instrument(app).expose(app, endpoint="/metrics")


# Global Exception Handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all exception handler for unexpected errors."""
    logger.error(
        "Unhandled exception",
        extra={
            "path": request.url.path,
            "method": request.method,
            "error": str(exc),
            "traceback": traceback.format_exc() if settings.debug else None,
        },
    )

    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected error occurred. Please try again later.",
            "path": request.url.path,
        },
    )


# Request Logging Middleware
@app.middleware("http")
async def log_requests(request: Request, call_next: Any) -> Response:
    """Log all requests with timing."""
    start_time = time.time()

    response = await call_next(request)

    process_time = (time.time() - start_time) * 1000  # ms
    logger.info(
        "Request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round(process_time, 2),
        },
    )

    return cast(Response, response)


# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Custom Validation Middleware
app.add_middleware(ValidationMiddleware)

# Trusted Host Middleware (in production)
if settings.env == "production" and settings.allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)


# Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return cast(Response, response)


@app.get("/")
async def root() -> Dict[str, Any]:
    return {
        "message": "Sports Betting Optimizer API",
        "version": "1.0.0",
        "endpoints": {"matches": "/api/matches", "analyze": "/api/analyze/{match_id}"},
    }


@app.get("/health")
async def health_check() -> JSONResponse:
    """Comprehensive health check endpoint."""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0",
        "checks": {},
    }

    # In a real app, we would check DB and Redis connections here.
    # For now, we just report them as not connected or skipped since we don't have them running in this env.
    health_status["checks"]["database"] = "skipped (not configured)"  # type: ignore
    health_status["checks"]["redis"] = "skipped (not configured)"  # type: ignore

    return JSONResponse(content=health_status, status_code=200)


@app.get("/api/matches/{match_id}", response_model=Match, tags=["Matches"])
@limiter.limit("60/minute")
async def get_single_match(
    request: Request,
    match_id: int = Path(..., ge=1, description="Match ID"),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Match:
    """Get a single match by ID."""
    return await get_match_by_id(match_id)


@app.get("/api/matches", response_model=MatchesResponse)
@limiter.limit("30/minute")
async def get_all_matches(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
    sport: str | None = Query(None, description="Filter by sport: football, tennis, or all"),
    status: str | None = Query(
        None, description="Filter by status: upcoming, live, completed, or all"
    ),
) -> MatchesResponse:
    """
    Fetch all available matches with odds from Superbet.ro
    Falls back to mock data if scraping fails.

    Query params:
    - sport: Filter by sport type (football, tennis, or all/none for both)
    - status: Filter by status (upcoming, live, completed, or all)
    """
    try:
        matches = await get_matches()

        # Filter by sport if specified
        if sport and sport != "all":
            matches = [m for m in matches if m.sport == sport]

        # Filter by status if specified
        # Status values are normalized to: upcoming, live, completed, canceled, postponed
        if status and status != "all":
            matches = [m for m in matches if m.status == status]

        logger.info(
            f"Retrieved {len(matches)} matches (sport: {sport or 'all'}, status: {status or 'all'})"
        )
        return MatchesResponse(matches=matches)
    except Exception as e:
        logger.error(f"Error fetching matches: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail="Unable to fetch matches. Please try again later."
        )


@app.post("/api/analyze/{match_id}", response_model=AnalysisResponse)
@limiter.limit("30/minute")
async def analyze_match(
    request: Request,
    match_id: int = Path(..., ge=1, description="Match ID must be positive"),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> AnalysisResponse:
    """
    Analyze a specific match using Poisson model, sentiment, and EV calculation

    Args:
        match_id: The ID of the match to analyze

    Returns:
        AnalysisResponse with predictions, probabilities, and betting recommendation
    """
    with prediction_latency.time():
        try:
            match = await get_match_by_id(match_id)  # More efficient lookup

            # Validate odds are positive and reasonable
            if match.odds.home_win <= 1.0 or match.odds.home_win > 100.0:
                raise HTTPException(
                    status_code=422, detail="Invalid odds: must be between 1.0 and 100.0"
                )

            logger.info(f"Analyzing match: {match.home_team} vs {match.away_team}")

            is_tennis = match.sport == "tennis"
            prediction_data = predict_match(match.home_team, match.away_team)

            # For tennis, set draw probability to 0 (draws not possible)
            if is_tennis:
                prediction_data["probabilities"]["draw"] = 0.0
                # Renormalize home/away probabilities to sum to 1
                total = (
                    prediction_data["probabilities"]["home_win"]
                    + prediction_data["probabilities"]["away_win"]
                )
                if total > 0:
                    prediction_data["probabilities"]["home_win"] /= total
                    prediction_data["probabilities"]["away_win"] /= total

            home_win_ev = calculate_ev_and_kelly(
                prediction_data["probabilities"]["home_win"],
                match.odds.home_win,
                bankroll=settings.default_bankroll,
                fractional_kelly=settings.kelly_fraction,
            )
            away_win_ev = calculate_ev_and_kelly(
                prediction_data["probabilities"]["away_win"],
                match.odds.away_win,
                bankroll=settings.default_bankroll,
                fractional_kelly=settings.kelly_fraction,
            )

            if is_tennis:
                # Tennis: only compare player 1 vs player 2 (no draw)
                best_ev = max(
                    ("Player 1", home_win_ev),
                    ("Player 2", away_win_ev),
                    key=lambda x: x[1]["ev"],
                )
            else:
                # Football: include draw option
                draw_odds = match.odds.draw if match.odds.draw is not None else 0.0
                draw_ev = calculate_ev_and_kelly(
                    prediction_data["probabilities"]["draw"],
                    draw_odds,
                    bankroll=settings.default_bankroll,
                    fractional_kelly=settings.kelly_fraction,
                )
                best_ev = max(
                    ("Home Win", home_win_ev),
                    ("Draw", draw_ev),
                    ("Away Win", away_win_ev),
                    key=lambda x: x[1]["ev"],
                )

            outcome, ev_data = best_ev

            recommendation_data = {
                "outcome": outcome,
                "ev": ev_data["ev"],
                "edge_percentage": ev_data["edge_percentage"],
                "recommended_bet": ev_data["recommended_bet"],
                "advice": ev_data["recommendation"],
                "confidence": (
                    "high"
                    if ev_data["ev"] > settings.confidence_threshold_high
                    else "medium"
                    if ev_data["ev"] > settings.confidence_threshold_medium
                    else "low"
                ),
                "kelly_fraction": ev_data.get("kelly_fraction", 0.0),
            }

            # Record metrics
            prediction_requests.labels(
                outcome=outcome, recommendation=recommendation_data["advice"]
            ).inc()

            # Check if match has already taken place and fetch result
            match_result = None
            try:
                # Parse kickoff time
                kickoff_str = match.kickoff
                if kickoff_str.endswith("Z"):
                    kickoff_str = kickoff_str[:-1]
                kickoff_dt = datetime.fromisoformat(kickoff_str)

                logger.info(
                    f"Checking result for {match.home_team} vs {match.away_team}, kickoff={kickoff_dt}"
                )

                # If kickoff has passed, try to fetch result
                if kickoff_dt < datetime.now(timezone.utc).replace(tzinfo=None):
                    # First check if we have stored result in recommendations table
                    from app.repositories.recommendation_repository import get_result_by_teams

                    async with get_session() as session:
                        stored_result = await get_result_by_teams(
                            session, match.home_team, match.away_team
                        )
                        logger.info(f"Stored result lookup: {stored_result}")
                        if stored_result:
                            match_result = MatchResult(
                                home_score=stored_result["home_score"],
                                away_score=stored_result["away_score"],
                                status="FINISHED",
                            )
                            logger.info(f"Using stored result: {match_result}")

                    # If no stored result, try external API based on sport
                    if not match_result:
                        if is_tennis:
                            result_data = await fetch_tennis_result(
                                player1=match.home_team,
                                player2=match.away_team,
                                match_date=kickoff_dt.date(),
                            )
                        else:
                            result_data = await fetch_match_result(
                                home_team=match.home_team,
                                away_team=match.away_team,
                                match_date=kickoff_dt.date(),
                            )
                        if result_data and result_data.get("status") == "FINISHED":
                            home_score = result_data.get("home_score")
                            away_score = result_data.get("away_score")
                            if home_score is not None and away_score is not None:
                                match_result = MatchResult(
                                    home_score=home_score,
                                    away_score=away_score,
                                    status="FINISHED",
                                )
                                logger.info(f"Using API result: {match_result}")
            except Exception as e:
                logger.warning(f"Could not fetch match result: {e}", exc_info=True)

            return AnalysisResponse(
                match_id=match_id,
                prediction=Prediction(**prediction_data),
                sentiment=Sentiment(score=0.0, interpretation="neutral"),
                recommendation=Recommendation(**recommendation_data),
                result=match_result,
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error analyzing match {match_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Analysis failed. Please try again later.")


@app.get("/api/matches/{match_id}/research", response_model=MatchResearch)
@limiter.limit("20/minute")
async def get_match_research(
    request: Request,
    match_id: int = Path(..., ge=1, description="Match ID"),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> MatchResearch:
    """
    Get research data for a match including news and tipster predictions.

    Returns cached data if available (30 min TTL).
    """
    try:
        match = await get_match_by_id(match_id)

        research = await fetch_match_research(
            match_id=match_id,
            home_team=match.home_team,
            away_team=match.away_team,
        )

        return research

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching research for match {match_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch match research")


def _generate_ticket_recommendations(
    value_bets: list[ValueBetResponse],
) -> tuple[TicketRecommendation | None, TicketRecommendation | None]:
    """Generate recommended tickets from value bets using consolidated service."""
    from app.services.daily_pick_service import generate_daily_picks

    if len(value_bets) < 2:
        return None, None

    # Convert ValueBetResponse to dict format for the service
    bets_as_dicts = [
        {
            "match_id": bet.match_id,
            "home_team": bet.home_team,
            "away_team": bet.away_team,
            "best_bet": bet.best_bet,
            "odds": bet.odds,
            "edge_percent": bet.edge_percent,
            "model_probability": bet.model_probability,
        }
        for bet in value_bets
    ]

    # Use consolidated service
    best_bet, alternative = generate_daily_picks(bets_as_dicts, max_legs=3, stake=10.0)

    # Convert service output to TicketRecommendation models
    main_ticket = TicketRecommendation(
        ticket_type=best_bet.get("ticket_type", "accumulator"),
        selections=[
            TicketSelection(
                home_team=sel["home_team"],
                away_team=sel["away_team"],
                bet_code=sel["bet_code"],
                odds=sel["odds"],
                edge_percent=sel["edge_percent"],
            )
            for sel in best_bet["selections"]
        ],
        combined_odds=best_bet["combined_odds"],
        stake_ron=best_bet["stake"],
        potential_win_ron=best_bet["potential_win"],
        description=best_bet.get("description", "Top 3 Accumulator"),
    )

    alt_ticket = TicketRecommendation(
        ticket_type=alternative.get("ticket_type", "system"),
        selections=[
            TicketSelection(
                home_team=sel["home_team"],
                away_team=sel["away_team"],
                bet_code=sel["bet_code"],
                odds=sel["odds"],
                edge_percent=sel["edge_percent"],
            )
            for sel in alternative["selections"]
        ],
        combined_odds=alternative["combined_odds"],
        stake_ron=alternative["stake"],
        potential_win_ron=alternative["potential_win"],
        description=alternative.get("description", "2/5 System"),
    )

    return main_ticket, alt_ticket


@app.get("/api/matches/value", response_model=ValueBetsResponse, tags=["Matches"])
@limiter.limit("30/minute")
async def get_value_bets(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
    sport: str | None = Query(None, description="Filter by sport: football, tennis, or all"),
) -> ValueBetsResponse:
    """Get today's value bets (top 10 matches with edge >= threshold).

    Query params:
    - sport: Filter by sport type (football, tennis, or all/none for both)
    """
    try:
        # Get matches from database (includes both football and tennis)
        matches = await get_matches()

        # Filter by sport
        football_matches = [m for m in matches if m.sport == "football"]
        tennis_matches = [m for m in matches if m.sport == "tennis"]

        # Convert football matches to dict format for value filter
        matches_data = []
        for m in football_matches:
            matches_data.append(
                {
                    "match_id": m.id,
                    "home_team": m.home_team,
                    "away_team": m.away_team,
                    "league": m.league or "Unknown",
                    "home_win_odds": m.odds.home_win,
                    "draw_odds": m.odds.draw,
                    "away_win_odds": m.odds.away_win,
                    "kickoff": m.kickoff,
                }
            )

        # Find football value bets
        football_value_bets = find_value_bets(matches_data) if matches_data else []

        # Convert tennis matches to dict format for value filter
        tennis_data = []
        for m in tennis_matches:
            tennis_data.append(
                {
                    "match_id": m.id,
                    "player1": m.home_team,
                    "player2": m.away_team,
                    "tournament": m.league or "Tennis",
                    "player1_odds": m.odds.home_win,
                    "player2_odds": m.odds.away_win,
                    "kickoff": m.kickoff,
                }
            )

        # Find tennis value bets
        tennis_value_bets: list[TennisValueBetResponse] = (
            find_tennis_value_bets(tennis_data) if tennis_data else []
        )

        # Convert to response models
        response_bets: list[ValueBetResponse] = []

        # Add football bets if not filtered to tennis only
        if not sport or sport in ("all", "football"):
            for bet in football_value_bets:
                response_bets.append(
                    ValueBetResponse(
                        match_id=bet.match_id,
                        home_team=bet.home_team,
                        away_team=bet.away_team,
                        league=bet.league,
                        kickoff=(
                            bet.kickoff.isoformat()
                            if hasattr(bet.kickoff, "isoformat")
                            else str(bet.kickoff)
                        ),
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
                        sport="football",
                        news_summary=bet.news_summary,
                        key_factors=bet.key_factors,
                    )
                )

        # Add tennis bets if not filtered to football only
        if not sport or sport in ("all", "tennis"):
            for tennis_bet in tennis_value_bets:
                response_bets.append(
                    ValueBetResponse(
                        match_id=tennis_bet.match_id,
                        home_team=tennis_bet.player1,
                        away_team=tennis_bet.player2,
                        league=tennis_bet.tournament,
                        kickoff=tennis_bet.kickoff,
                        home_odds=tennis_bet.player1_odds,
                        draw_odds=None,  # No draw in tennis
                        away_odds=tennis_bet.player2_odds,
                        best_bet="Home" if tennis_bet.best_bet == "Player 1" else "Away",
                        odds=tennis_bet.odds,
                        edge_percent=tennis_bet.edge_percent,
                        model_probability=tennis_bet.model_probability,
                        implied_probability=tennis_bet.implied_probability,
                        stake_ron=tennis_bet.stake_ron,
                        potential_win_ron=tennis_bet.potential_win_ron,
                        sport="tennis",
                    )
                )

        # Sort by edge percentage descending
        response_bets.sort(key=lambda x: x.edge_percent, reverse=True)

        # Generate ticket recommendations from ALL bets (football + tennis)
        # This matches what Telegram sends - both sports combined
        main_ticket, alt_ticket = _generate_ticket_recommendations(response_bets)

        total_analyzed = len(matches_data) + (len(tennis_data) if tennis_data else 0)

        return ValueBetsResponse(
            value_bets=response_bets,
            total_matches_analyzed=total_analyzed,
            daily_budget_ron=settings.daily_budget_ron,
            min_edge_threshold=settings.min_edge_threshold * 100,
            recommended_ticket=main_ticket,
            alternative_ticket=alt_ticket,
        )

    except Exception as e:
        logger.error(f"Error fetching value bets: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail="Unable to fetch value bets. Please try again later."
        )


@app.post("/api/jobs/value-bets/trigger", tags=["Jobs"])
async def trigger_value_bets_job(
    _user: Dict[str, Any] = Depends(get_current_user),
    async_mode: bool = Query(True, description="Run job asynchronously and return job ID"),
) -> Dict[str, Any]:
    """Manually trigger the daily value bets job.

    If async_mode=True (default), returns immediately with a job_id that can be polled.
    If async_mode=False, blocks until completion.
    """
    from app.jobs.daily_value_bets_job import (
        run_daily_value_bets_job,
        run_daily_value_bets_job_with_progress,
    )
    from app.services.job_status_service import start_job

    if async_mode:
        # Start job in background and return job ID
        async def job_wrapper(job_id: str) -> Dict[str, Any]:
            return await run_daily_value_bets_job_with_progress(job_id)

        job = start_job(job_wrapper)
        return {"status": "started", "job_id": job.job_id}
    else:
        # Run synchronously (blocks until done)
        await run_daily_value_bets_job()
        return {"status": "completed"}


@app.get("/api/jobs/{job_id}/status", tags=["Jobs"])
async def get_job_status(
    job_id: str,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get the status of a background job."""
    from app.services.job_status_service import get_job

    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    return {
        "job_id": job.job_id,
        "status": job.status.value,
        "progress": job.progress,
        "message": job.message,
        "result": job.result if job.status.value == "completed" else None,
        "error": job.error,
    }


@app.post("/api/jobs/results-checker/trigger", tags=["Jobs"])
async def trigger_results_checker_job(
    _user: Dict[str, Any] = Depends(get_current_user),
    async_mode: bool = Query(True, description="Run job asynchronously and return job ID"),
) -> Dict[str, Any]:
    """Manually trigger the results checker job.

    If async_mode=True (default), returns immediately with a job_id that can be polled.
    If async_mode=False, blocks until completion.
    """
    from app.jobs.results_checker_job import (
        run_results_checker_job,
        run_results_checker_job_with_progress,
    )
    from app.services.job_status_service import start_job

    if async_mode:
        # Start job in background and return job ID
        async def job_wrapper(job_id: str) -> Dict[str, Any]:
            return await run_results_checker_job_with_progress(job_id)

        job = start_job(job_wrapper)
        return {"status": "started", "job_id": job.job_id}
    else:
        # Run synchronously (blocks until done)
        await run_results_checker_job()
        return {"status": "completed"}


@app.post("/api/jobs/match-refresh/trigger", tags=["Jobs"])
@limiter.limit("4/minute")
async def trigger_match_refresh_job(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Manually trigger the match refresh job.

    Refreshes match data from SofaScore while preserving existing odds.
    Returns immediately with results (runs synchronously as it's quick).
    """
    from app.jobs.match_refresh_job import run_match_refresh_job

    try:
        result = await run_match_refresh_job()
        return {"status": "completed", "result": result}
    except Exception as e:
        logger.error(f"Match refresh job failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Match refresh failed: {str(e)}")


@app.get("/api/recommendations", tags=["Recommendations"])
@limiter.limit("30/minute")
async def get_recommendations(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
    status: Optional[str] = Query(
        None, description="Filter: pending, finished, upcoming, or null for all"
    ),
    limit: int = Query(50, description="Maximum results to return"),
) -> Dict[str, Any]:
    """Get betting recommendations with optional status filter."""
    from app.db.session import get_session
    from app.repositories.recommendation_repository import get_profit_summary
    from app.repositories.recommendation_repository import get_recommendations as get_recs

    async with get_session() as session:
        recs = await get_recs(session, status_filter=status, limit=limit)
        summary = await get_profit_summary(session)

        return {
            "recommendations": [
                {
                    "id": r.id,
                    "date": r.date.isoformat() if r.date else None,
                    "home_team": r.home_team,
                    "away_team": r.away_team,
                    "league": r.league,
                    "kickoff": r.kickoff.isoformat() if r.kickoff else None,
                    "best_bet": r.best_bet,
                    "odds": float(r.odds) if r.odds else None,
                    "edge_percent": float(r.edge_percent) if r.edge_percent else None,
                    "stake_ron": float(r.stake_ron) if r.stake_ron else None,
                    "home_score": r.home_score,
                    "away_score": r.away_score,
                    "outcome": r.outcome,
                    "profit_ron": float(r.profit_ron) if r.profit_ron else None,
                }
                for r in recs
            ],
            "summary": summary,
        }


@app.get("/api/tickets/results", tags=["Tickets"])
@limiter.limit("30/minute")
async def get_ticket_results_history(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
    limit: int = 30,
) -> Dict[str, Any]:
    """Get historical ticket results and statistics."""
    from app.services.ticket_results_service import get_ticket_results, get_ticket_stats

    results = get_ticket_results(limit=limit)
    stats = get_ticket_stats()

    return {
        "results": [r.model_dump() for r in results],
        "stats": stats,
    }


# Daily Picks Endpoints
def _determine_bet_result(bet_code: str, home_score: int, away_score: int) -> str:
    """Determine if a bet won based on bet code and scores."""
    # Normalize bet code to handle various formats
    code = bet_code.upper().strip() if bet_code else ""

    # Home win codes: "1", "HOME", "PLAYER 1"
    if code in ("1", "HOME", "PLAYER 1"):
        return "won" if home_score > away_score else "lost"
    # Draw codes: "X", "DRAW"
    if code in ("X", "DRAW"):
        return "won" if home_score == away_score else "lost"
    # Away win codes: "2", "AWAY", "PLAYER 2"
    if code in ("2", "AWAY", "PLAYER 2"):
        return "won" if away_score > home_score else "lost"

    return "pending"


async def _enrich_picks_with_match_data(picks_data: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich pick selections with match kickoff data and results."""
    try:
        matches = await get_matches()
        match_lookup = {m.id: m for m in matches}

        # Collect all team pairs to look up
        team_pairs: list[tuple[str, str]] = []
        for ticket_key in ["best_bet", "alternative"]:
            if ticket_key in picks_data:
                for sel in picks_data[ticket_key].get("selections", []):
                    home_team = sel.get("home_team")
                    away_team = sel.get("away_team")
                    if home_team and away_team:
                        team_pairs.append((home_team, away_team))

        # Fetch all results in a single session with batch query
        results_cache: Dict[tuple[str, str], Dict[str, Any]] = {}
        if team_pairs:
            try:
                from app.repositories.recommendation_repository import get_results_by_teams_batch

                async with get_session() as session:
                    results_cache = await get_results_by_teams_batch(session, team_pairs)
            except Exception as e:
                logger.debug(f"Could not fetch results: {e}")

        # Enrich selections with match data and results
        for ticket_key in ["best_bet", "alternative"]:
            if ticket_key in picks_data:
                for sel in picks_data[ticket_key].get("selections", []):
                    match_id = sel.get("match_id")
                    if match_id and match_id in match_lookup:
                        match = match_lookup[match_id]
                        if not sel.get("kickoff"):
                            sel["kickoff"] = match.kickoff
                        if not sel.get("sport"):
                            sel["sport"] = match.sport

                    # Apply cached result
                    home_team = sel.get("home_team")
                    away_team = sel.get("away_team")
                    if home_team and away_team:
                        result = results_cache.get((home_team, away_team))
                        if result and result.get("home_score") is not None:
                            home_score = result["home_score"]
                            away_score = result["away_score"]
                            bet_code = sel.get("bet_code", "")

                            sel["result"] = _determine_bet_result(bet_code, home_score, away_score)
                            sel["home_score"] = home_score
                            sel["away_score"] = away_score
    except Exception as e:
        logger.warning(f"Failed to enrich picks with match data: {e}")

    return picks_data


@app.get("/api/daily-picks/today", tags=["Daily Picks"])
@limiter.limit("30/minute")
async def get_todays_picks(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get today's daily picks (Best Bet + Alternative)."""
    from datetime import date

    from app.repositories.daily_pick_repository import get_daily_pick_by_date
    from app.services.daily_pick_service import format_daily_pick_for_api

    async with get_session() as session:
        pick = await get_daily_pick_by_date(session, date.today())
        if not pick:
            raise HTTPException(status_code=404, detail="No picks for today yet")

        result = format_daily_pick_for_api(pick)
        return await _enrich_picks_with_match_data(result)


@app.get("/api/daily-picks/recent", tags=["Daily Picks"])
@limiter.limit("30/minute")
async def get_recent_picks(
    request: Request,
    limit: int = Query(default=7, ge=1, le=30),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get recent daily picks with summary stats."""
    from datetime import date, timedelta

    from app.repositories.daily_pick_repository import get_recent_daily_picks
    from app.services.daily_pick_service import format_daily_pick_for_api

    async with get_session() as session:
        picks = await get_recent_daily_picks(session, limit)
        formatted = [format_daily_pick_for_api(p) for p in picks]

        # Enrich with match data
        enriched = [await _enrich_picks_with_match_data(f) for f in formatted]

        # Calculate this week stats
        week_ago = date.today() - timedelta(days=7)
        week_picks = [p for p in picks if p.date >= week_ago]
        week_pnl = sum(
            (p.best_bet_pnl or 0) + (p.alt_pnl or 0)
            for p in week_picks
            if p.best_bet_result != "pending"
        )
        days_profitable = len(
            [
                p
                for p in week_picks
                if p.best_bet_result != "pending" and ((p.best_bet_pnl or 0) + (p.alt_pnl or 0)) > 0
            ]
        )

        return {
            "picks": enriched,
            "this_week_pnl": round(week_pnl, 2),
            "days_profitable": days_profitable,
            "total_days": len([p for p in week_picks if p.best_bet_result != "pending"]),
        }


@app.patch("/api/daily-picks/{pick_date}/placed", tags=["Daily Picks"])
@limiter.limit("30/minute")
async def mark_pick_as_placed(
    request: Request,
    pick_date: str = Path(..., description="Date in YYYY-MM-DD format"),
    ticket_type: str = Query(..., description="'best_bet' or 'alt'"),
    placed: bool = Query(True, description="Whether the bet was placed"),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mark a daily pick as placed/not placed by the user."""
    from datetime import date as date_type

    from app.repositories.daily_pick_repository import get_daily_pick_by_date

    if ticket_type not in ("best_bet", "alt"):
        raise HTTPException(status_code=400, detail="ticket_type must be 'best_bet' or 'alt'")

    try:
        parsed_date = date_type.fromisoformat(pick_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    async with get_session() as session:
        pick = await get_daily_pick_by_date(session, parsed_date)
        if not pick:
            raise HTTPException(status_code=404, detail=f"No picks for date {pick_date}")

        if ticket_type == "best_bet":
            pick.best_bet_placed = placed
        else:
            pick.alt_placed = placed

        await session.commit()
        await session.refresh(pick)

        return {
            "date": pick_date,
            "ticket_type": ticket_type,
            "placed": placed,
            "best_bet_placed": pick.best_bet_placed,
            "alt_placed": pick.alt_placed,
        }


@app.get("/api/track-record", tags=["Daily Picks"])
@limiter.limit("30/minute")
async def get_track_record(
    request: Request,
    days: Optional[int] = Query(default=None, ge=1, le=365),
    limit: int = Query(default=30, ge=1, le=100),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get full track record with stats and history."""
    from app.repositories.daily_pick_repository import (
        get_recent_daily_picks,
        get_track_record_stats,
    )
    from app.services.daily_pick_service import format_daily_pick_for_api

    async with get_session() as session:
        stats = await get_track_record_stats(session, days)
        picks = await get_recent_daily_picks(session, limit)
        formatted = [format_daily_pick_for_api(p) for p in picks]

        return {
            "best_bet": stats["best_bet"],
            "alternative": stats["alternative"],
            "daily_history": formatted,
        }


# =============================================================================
# Admin Endpoints - Test Data Management
# =============================================================================

TEST_PREFIX = "[TEST]"


def _get_test_matches() -> list[Dict[str, Any]]:
    """Generate test matches with different statuses."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    return [
        # Football - Upcoming (2 hours from now)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} FC Barcelona",
            "away_team": f"{TEST_PREFIX} Real Madrid",
            "league": f"{TEST_PREFIX} La Liga",
            "kickoff": (now + timedelta(hours=2)).isoformat(),
            "home_win_odds": 2.10,
            "draw_odds": 3.40,
            "away_win_odds": 3.20,
        },
        # Football - Live (started 1 hour ago)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Manchester United",
            "away_team": f"{TEST_PREFIX} Liverpool",
            "league": f"{TEST_PREFIX} Premier League",
            "kickoff": (now - timedelta(hours=1)).isoformat(),
            "home_win_odds": 2.50,
            "draw_odds": 3.30,
            "away_win_odds": 2.80,
            "status": "live",
        },
        # Football - Completed (finished 5 hours ago)
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Bayern Munich",
            "away_team": f"{TEST_PREFIX} Borussia Dortmund",
            "league": f"{TEST_PREFIX} Bundesliga",
            "kickoff": (now - timedelta(hours=5)).isoformat(),
            "home_win_odds": 1.85,
            "draw_odds": 3.60,
            "away_win_odds": 4.00,
            "status": "completed",
        },
        # Football - Canceled
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} Juventus",
            "away_team": f"{TEST_PREFIX} AC Milan",
            "league": f"{TEST_PREFIX} Serie A",
            "kickoff": (now - timedelta(hours=2)).isoformat(),
            "home_win_odds": 2.20,
            "draw_odds": 3.25,
            "away_win_odds": 3.40,
            "status": "canceled",
        },
        # Football - Postponed
        {
            "sport": "football",
            "home_team": f"{TEST_PREFIX} PSG",
            "away_team": f"{TEST_PREFIX} Marseille",
            "league": f"{TEST_PREFIX} Ligue 1",
            "kickoff": (now + timedelta(hours=1)).isoformat(),
            "home_win_odds": 1.70,
            "draw_odds": 3.80,
            "away_win_odds": 5.00,
            "status": "postponed",
        },
        # Tennis - Upcoming
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Novak Djokovic",
            "player2": f"{TEST_PREFIX} Rafael Nadal",
            "tournament": f"{TEST_PREFIX} Australian Open",
            "kickoff": (now + timedelta(hours=3)).isoformat(),
            "odds1": 1.65,
            "odds2": 2.25,
        },
        # Tennis - Live
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Carlos Alcaraz",
            "player2": f"{TEST_PREFIX} Jannik Sinner",
            "tournament": f"{TEST_PREFIX} Wimbledon",
            "kickoff": (now - timedelta(hours=2)).isoformat(),
            "odds1": 1.90,
            "odds2": 1.95,
            "status": "live",
        },
        # Tennis - Completed
        {
            "sport": "tennis",
            "player1": f"{TEST_PREFIX} Roger Federer",
            "player2": f"{TEST_PREFIX} Andy Murray",
            "tournament": f"{TEST_PREFIX} US Open",
            "kickoff": (now - timedelta(hours=6)).isoformat(),
            "odds1": 1.50,
            "odds2": 2.60,
            "status": "completed",
        },
    ]


@app.post("/api/admin/test-data", tags=["Admin"])
@limiter.limit("5/minute")
async def add_test_data(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Add test matches for UI testing. All matches are tagged with [TEST] prefix."""
    import json

    from sqlalchemy.dialects.postgresql import insert

    from app.db.models import ScrapedMatchCache

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    test_matches = _get_test_matches()

    async with get_session() as session:
        count = 0
        for match in test_matches:
            sport = match.get("sport", "football")

            if sport == "tennis":
                home_team = match.get("player1", "")
                away_team = match.get("player2", "")
                home_odds = match.get("odds1", 0)
                away_odds = match.get("odds2", 0)
                draw_odds = None
                league = match.get("tournament", "Unknown")
            else:
                home_team = match.get("home_team", "")
                away_team = match.get("away_team", "")
                home_odds = match.get("home_win_odds", 0)
                away_odds = match.get("away_win_odds", 0)
                draw_odds = match.get("draw_odds")
                league = match.get("league", "Unknown")

            kickoff_str = match.get("kickoff")
            kickoff = datetime.fromisoformat(kickoff_str) if kickoff_str else now

            stmt = insert(ScrapedMatchCache).values(
                sport=sport,
                home_team=home_team,
                away_team=away_team,
                league=league,
                kickoff=kickoff,
                home_odds=home_odds,
                draw_odds=draw_odds,
                away_odds=away_odds,
                scraped_at=now,
                match_data=json.dumps(match, default=str),
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_match_cache",
                set_={
                    "home_odds": stmt.excluded.home_odds,
                    "draw_odds": stmt.excluded.draw_odds,
                    "away_odds": stmt.excluded.away_odds,
                    "scraped_at": stmt.excluded.scraped_at,
                    "match_data": stmt.excluded.match_data,
                },
            )
            await session.execute(stmt)
            count += 1

        await session.commit()

    return {
        "success": True,
        "message": f"Added {count} test matches",
        "matches_added": count,
        "prefix": TEST_PREFIX,
    }


@app.delete("/api/admin/test-data", tags=["Admin"])
@limiter.limit("5/minute")
async def remove_test_data(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Remove all test matches (those with [TEST] prefix)."""
    from sqlalchemy import delete

    from app.db.models import ScrapedMatchCache

    async with get_session() as session:
        stmt = delete(ScrapedMatchCache).where(ScrapedMatchCache.home_team.startswith(TEST_PREFIX))
        result = await session.execute(stmt)
        deleted: int = getattr(result, "rowcount", 0) or 0
        await session.commit()

    return {
        "success": True,
        "message": f"Removed {deleted} test matches",
        "matches_removed": deleted,
        "prefix": TEST_PREFIX,
    }


@app.get("/api/admin/test-data", tags=["Admin"])
@limiter.limit("30/minute")
async def list_test_data(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List all test matches currently in the system."""
    import json

    from sqlalchemy import select

    from app.db.models import ScrapedMatchCache

    async with get_session() as session:
        stmt = select(ScrapedMatchCache).where(ScrapedMatchCache.home_team.startswith(TEST_PREFIX))
        result = await session.execute(stmt)
        matches = result.scalars().all()

        test_matches = []
        for m in matches:
            match_data = json.loads(m.match_data) if m.match_data else {}
            test_matches.append(
                {
                    "sport": m.sport,
                    "home_team": m.home_team,
                    "away_team": m.away_team,
                    "league": m.league,
                    "kickoff": m.kickoff.isoformat() if m.kickoff else None,
                    "status": match_data.get("status", "computed"),
                    "odds": {
                        "home": float(m.home_odds),
                        "draw": float(m.draw_odds) if m.draw_odds else None,
                        "away": float(m.away_odds),
                    },
                }
            )

    return {
        "success": True,
        "count": len(test_matches),
        "matches": test_matches,
        "prefix": TEST_PREFIX,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)  # nosec B104
