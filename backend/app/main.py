from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import List
import logging

from app.models.match import Match, MatchAnalysis, MatchesResponse, AnalysisResponse
from app.adapters.odds_harvester_adapter import get_matches
from app.adapters.penaltyblog_adapter import predict_match
from app.adapters.ev_calculator_adapter import calculate_ev_and_kelly

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Sports Betting Optimizer", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {
        "message": "Sports Betting Optimizer API",
        "version": "1.0.0",
        "endpoints": {
            "matches": "/api/matches",
            "analyze": "/api/analyze/{match_id}"
        }
    }

@app.get("/api/matches", response_model=MatchesResponse)
async def get_all_matches():
    """
    Fetch all available matches with odds from Superbet.ro
    Falls back to mock data if scraping fails
    """
    try:
        matches = await get_matches()
        logger.info(f"Retrieved {len(matches)} matches")
        return MatchesResponse(matches=matches)
    except Exception as e:
        logger.error(f"Error fetching matches: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/analyze/{match_id}", response_model=AnalysisResponse)
async def analyze_match(match_id: int):
    """
    Analyze a specific match using Poisson model, sentiment, and EV calculation

    Args:
        match_id: The ID of the match to analyze

    Returns:
        AnalysisResponse with predictions, probabilities, and betting recommendation
    """
    try:
        matches = await get_matches()

        match = next((m for m in matches if m.id == match_id), None)
        if not match:
            raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

        logger.info(f"Analyzing match: {match.home_team} vs {match.away_team}")

        prediction = predict_match(match.home_team, match.away_team)

        home_win_ev = calculate_ev_and_kelly(
            prediction["probabilities"]["home_win"],
            match.odds.home_win,
            bankroll=1000
        )
        draw_ev = calculate_ev_and_kelly(
            prediction["probabilities"]["draw"],
            match.odds.draw,
            bankroll=1000
        )
        away_win_ev = calculate_ev_and_kelly(
            prediction["probabilities"]["away_win"],
            match.odds.away_win,
            bankroll=1000
        )

        best_ev = max(
            ("Home Win", home_win_ev),
            ("Draw", draw_ev),
            ("Away Win", away_win_ev),
            key=lambda x: x[1]["ev"]
        )

        outcome, ev_data = best_ev

        recommendation = {
            "outcome": outcome,
            "ev": ev_data["ev"],
            "edge_percentage": ev_data["edge_percentage"],
            "recommended_bet": ev_data["recommended_bet"],
            "advice": ev_data["recommendation"],
            "confidence": "high" if ev_data["ev"] > 0.1 else "medium" if ev_data["ev"] > 0.05 else "low"
        }

        analysis = MatchAnalysis(
            match_id=match_id,
            prediction=prediction,
            sentiment={"score": 0.0, "interpretation": "neutral"},
            recommendation=recommendation,
            all_outcomes={
                "home_win": home_win_ev,
                "draw": draw_ev,
                "away_win": away_win_ev
            }
        )

        logger.info(f"Analysis complete: {recommendation['advice']} on {outcome} ({recommendation['edge_percentage']:.1f}% edge)")

        return AnalysisResponse(
            match_id=match_id,
            prediction=analysis.prediction,
            sentiment=analysis.sentiment,
            recommendation=analysis.recommendation
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error analyzing match {match_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
