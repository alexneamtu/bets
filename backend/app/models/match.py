from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
from datetime import datetime

class Odds(BaseModel):
    """Betting odds for 1X2 market"""
    home_win: float = Field(..., alias="1", description="Odds for home win")
    draw: float = Field(..., alias="X", description="Odds for draw")
    away_win: float = Field(..., alias="2", description="Odds for away win")

    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "1": 2.10,
                "X": 3.40,
                "2": 3.20
            }
        }

class Match(BaseModel):
    """Match data with odds"""
    id: int
    home_team: str
    away_team: str
    odds: Odds
    kickoff: str
    league: Optional[str] = "Liga 1"

    class Config:
        json_schema_extra = {
            "example": {
                "id": 1,
                "home_team": "FCSB",
                "away_team": "CFR Cluj",
                "odds": {
                    "1": 2.10,
                    "X": 3.40,
                    "2": 3.20
                },
                "kickoff": "2026-01-18T19:00:00Z",
                "league": "Liga 1"
            }
        }

class Probabilities(BaseModel):
    """Predicted probabilities for match outcomes"""
    home_win: float
    draw: float
    away_win: float

class Prediction(BaseModel):
    """Match prediction from Poisson model"""
    probabilities: Probabilities
    expected_score: str
    expected_home_goals: float
    expected_away_goals: float

class Sentiment(BaseModel):
    """News sentiment analysis"""
    score: float = Field(..., description="Sentiment score from -1 to 1")
    interpretation: str = Field(..., description="positive, neutral, or negative")

class Recommendation(BaseModel):
    """Betting recommendation with EV calculation"""
    outcome: str
    ev: float
    edge_percentage: float
    recommended_bet: float
    advice: str
    confidence: str

class MatchAnalysis(BaseModel):
    """Complete analysis of a match"""
    match_id: int
    prediction: Prediction
    sentiment: Sentiment
    recommendation: Recommendation
    all_outcomes: Optional[Dict[str, Any]] = None

class MatchesResponse(BaseModel):
    """Response containing list of matches"""
    matches: list[Match]

class AnalysisResponse(BaseModel):
    """Response containing match analysis"""
    match_id: int
    prediction: Prediction
    sentiment: Sentiment
    recommendation: Recommendation
