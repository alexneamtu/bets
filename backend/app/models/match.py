from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Odds(BaseModel):
    """Betting odds for 1X2 market (football) or head-to-head (tennis)"""

    home_win: float = Field(..., alias="1", description="Odds for home win", gt=1.0, lt=100.0)
    draw: Optional[float] = Field(
        None, alias="X", description="Odds for draw (None for tennis)", gt=1.0, lt=100.0
    )
    away_win: float = Field(..., alias="2", description="Odds for away win", gt=1.0, lt=100.0)

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={"example": {"1": 2.10, "X": 3.40, "2": 3.20}},
    )

    @field_validator("home_win", "away_win")
    @classmethod
    def validate_odds(cls, v: float) -> float:
        if v <= 1.0:
            raise ValueError("Odds must be greater than 1.0")
        if v > 100.0:
            raise ValueError("Odds must be less than 100.0")
        return v

    @field_validator("draw")
    @classmethod
    def validate_draw_odds(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if v <= 1.0:
                raise ValueError("Odds must be greater than 1.0")
            if v > 100.0:
                raise ValueError("Odds must be less than 100.0")
        return v


class Match(BaseModel):
    """Match data with odds"""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "home_team": "FCSB",
                "away_team": "CFR Cluj",
                "odds": {"1": 2.10, "X": 3.40, "2": 3.20},
                "kickoff": "2026-01-18T19:00:00Z",
                "league": "Liga 1",
                "sport": "football",
            }
        }
    )

    id: int = Field(..., gt=0)
    home_team: str = Field(..., min_length=1, max_length=100)
    away_team: str = Field(..., min_length=1, max_length=100)
    odds: Odds
    kickoff: str
    league: Optional[str] = "Liga 1"
    sport: str = Field(default="football", description="Sport type: football, tennis, etc.")
    status: str = Field(
        default="upcoming",
        description="Match status: upcoming, live, completed, canceled, postponed",
    )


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
    most_likely_score: str = ""
    most_likely_score_probability: float = 0.0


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
    kelly_fraction: float = 0.0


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


class MatchResult(BaseModel):
    """Match result for completed matches"""

    home_score: int
    away_score: int
    status: str = "FINISHED"


class AnalysisResponse(BaseModel):
    """Response containing match analysis"""

    match_id: int
    prediction: Prediction
    sentiment: Sentiment
    recommendation: Recommendation
    result: Optional[MatchResult] = None


class NewsItem(BaseModel):
    """News item about a team or match"""

    headline: str = Field(..., min_length=1, max_length=500)
    source: str = Field(..., min_length=1, max_length=100)
    url: str = Field(..., min_length=1)
    sentiment: str = Field(default="neutral")  # negative, neutral, positive
    category: str = Field(..., min_length=1)  # injury, lineup, form, suspension, general


class TipsterPrediction(BaseModel):
    """Betting tip from a tipster or community"""

    source: str = Field(..., min_length=1, max_length=100)
    prediction: str = Field(..., min_length=1, max_length=100)
    confidence: str = Field(default="medium")  # low, medium, high
    reasoning: str = Field(default="")


class MatchResearch(BaseModel):
    """Research data for a match including news and tips"""

    match_id: int = Field(..., gt=0)
    home_team: str
    away_team: str
    news_items: list[NewsItem] = Field(default_factory=list)
    tipster_predictions: list[TipsterPrediction] = Field(default_factory=list)
    consensus: str = Field(default="No data available")
    key_factors: list[str] = Field(default_factory=list)
    fetched_at: datetime
    cached: bool = False


class ValueBetResponse(BaseModel):
    """Response model for a value bet."""

    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff: str
    home_odds: float
    draw_odds: Optional[float] = None  # None for tennis (no draw possible)
    away_odds: float
    best_bet: str
    odds: float
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    potential_win_ron: float
    sport: str = "football"
    news_summary: Optional[str] = None
    key_factors: Optional[list[str]] = None


class TicketSelection(BaseModel):
    """A single selection in a ticket."""

    home_team: str
    away_team: str
    bet_code: str  # "1", "X", or "2"
    odds: float
    edge_percent: float


class TicketRecommendation(BaseModel):
    """Recommended playable ticket."""

    ticket_type: str  # "accumulator" or "system"
    selections: list[TicketSelection]
    combined_odds: float
    stake_ron: float
    potential_win_ron: float
    description: str  # e.g., "Top 3 Accumulator" or "2/5 System"


class TicketResult(BaseModel):
    """Historical ticket result."""

    date: str
    ticket_type: str
    selections_won: int
    selections_total: int
    combined_odds: float
    stake_ron: float
    profit_ron: float
    won: bool


class ValueBetsResponse(BaseModel):
    """Response model for value bets endpoint."""

    value_bets: list[ValueBetResponse]
    total_matches_analyzed: int
    daily_budget_ron: float
    min_edge_threshold: float
    recommended_ticket: Optional[TicketRecommendation] = None
    alternative_ticket: Optional[TicketRecommendation] = None


# Tennis models
class TennisOdds(BaseModel):
    """Betting odds for tennis head-to-head market"""

    player1_win: float = Field(
        ..., alias="1", description="Odds for player 1 win", gt=1.0, lt=100.0
    )
    player2_win: float = Field(
        ..., alias="2", description="Odds for player 2 win", gt=1.0, lt=100.0
    )

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={"example": {"1": 1.45, "2": 2.75}},
    )


class TennisMatch(BaseModel):
    """Tennis match data with odds"""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "player1": "Novak Djokovic",
                "player2": "Carlos Alcaraz",
                "odds": {"1": 1.65, "2": 2.25},
                "kickoff": "2026-01-20T14:00:00Z",
                "tournament": "ATP - Australian Open",
            }
        }
    )

    id: int = Field(..., gt=0)
    player1: str = Field(..., min_length=1, max_length=100)
    player2: str = Field(..., min_length=1, max_length=100)
    odds: TennisOdds
    kickoff: str
    tournament: str = "ATP Tour"


class TennisValueBetResponse(BaseModel):
    """Response model for a tennis value bet."""

    match_id: int
    player1: str
    player2: str
    tournament: str
    kickoff: str
    player1_odds: float
    player2_odds: float
    best_bet: str  # "Player 1" or "Player 2"
    odds: float
    edge_percent: float
    model_probability: float
    implied_probability: float
    stake_ron: float
    potential_win_ron: float
    sport: str = "tennis"


class TennisValueBetsResponse(BaseModel):
    """Response model for tennis value bets endpoint."""

    value_bets: list[TennisValueBetResponse]
    total_matches_analyzed: int
    daily_budget_ron: float
    min_edge_threshold: float


# Daily Picks Models
class DailyPickSelection(BaseModel):
    """Single selection in a daily pick ticket."""

    home_team: str
    away_team: str
    bet_code: str  # "1", "X", "2"
    odds: float
    edge_percent: float
    match_id: Optional[int] = None
    kickoff: Optional[str] = None
    sport: Optional[str] = None
    result: Optional[str] = None  # "won", "lost", "pending"
    home_score: Optional[int] = None
    away_score: Optional[int] = None


class DailyPickTicket(BaseModel):
    """Single ticket (Best Bet or Alternative)."""

    selections: list[DailyPickSelection]
    combined_odds: float
    stake: float
    potential_win: float
    confidence: Optional[float] = None
    result: str = "pending"  # pending/won/lost
    pnl: Optional[float] = None


class DailyPickResponse(BaseModel):
    """Response for a single day's picks."""

    date: str
    best_bet: DailyPickTicket
    alternative: DailyPickTicket


class RecentPicksResponse(BaseModel):
    """Response for recent daily picks."""

    picks: list[DailyPickResponse]
    this_week_pnl: float
    days_profitable: int
    total_days: int


class TrackRecordStats(BaseModel):
    """Statistics for a ticket type."""

    total_picks: int
    wins: int
    win_rate: float
    total_pnl: float
    total_staked: float
    roi: float


class TrackRecordResponse(BaseModel):
    """Full track record response."""

    best_bet: TrackRecordStats
    alternative: TrackRecordStats
    daily_history: list[DailyPickResponse]
