"""
Dixon-Coles model adapter using penaltyblog package.
This will replace the simplified Poisson model when historical data is available.
"""
from typing import Dict, Any, Optional
import pandas as pd
from penaltyblog.models import DixonColesGoalModel # type: ignore
from app.config import settings
import logging
from app.adapters.penaltyblog_adapter import predict_match as predict_match_poisson

logger = logging.getLogger(__name__)

class DixonColesPredictor:
    """Dixon-Coles model for match prediction."""

    def __init__(self) -> None:
        self.model: Optional[Any] = None
        self.is_fitted: bool = False

    def fit(self, historical_data: pd.DataFrame) -> None:
        """
        Fit the Dixon-Coles model to historical match data.

        Args:
            historical_data: DataFrame with columns:
                - home_team: str
                - away_team: str
                - home_goals: int
                - away_goals: int
                - match_date: datetime
        """
        logger.info("Fitting Dixon-Coles model...")
        # Note: penaltyblog API might vary slightly by version. 
        # DixonColesGoalModel expects specific dataframe structure.
        self.model = DixonColesGoalModel(
            historical_data["home_goals"],
            historical_data["away_goals"],
            historical_data["home_team"],
            historical_data["away_team"],
            historical_data["match_date"]
        )

        # Fit model with time decay weighting
        # Assuming model.fit() handles optimization
        self.model.fit()

        self.is_fitted = True
        logger.info("Dixon-Coles model fitted successfully")

    def predict(self, home_team: str, away_team: str) -> Dict[str, Any]:
        """
        Predict match outcome using Dixon-Coles model.

        Returns:
            Dictionary with probabilities and expected goals
        """
        if not self.is_fitted or not self.model:
            raise ValueError("Model must be fitted before prediction")

        prediction = self.model.predict(home_team, away_team)

        return {
            "probabilities": {
                "home_win": prediction.home_win,
                "draw": prediction.draw,
                "away_win": prediction.away_win
            },
            "expected_home_goals": prediction.home_exp,
            "expected_away_goals": prediction.away_exp,
            "expected_score": f"{prediction.home_exp:.1f} - {prediction.away_exp:.1f}"
        }

# Global predictor instance (singleton pattern)
_predictor: Optional[DixonColesPredictor] = None

def get_predictor() -> DixonColesPredictor:
    """Get or create Dixon-Coles predictor."""
    global _predictor
    if _predictor is None:
        _predictor = DixonColesPredictor()
    return _predictor

def predict_match_dixon_coles(
    home_team: str,
    away_team: str
) -> Dict[str, Any]:
    """
    Predict match using Dixon-Coles model if available,
    otherwise fall back to simplified Poisson.
    """
    predictor = get_predictor()

    if predictor.is_fitted:
        logger.info(f"Using Dixon-Coles for {home_team} vs {away_team}")
        try:
            return predictor.predict(home_team, away_team)
        except Exception as e:
            logger.error(f"Dixon-Coles prediction failed: {e}")
            return predict_match_poisson(home_team, away_team)
    else:
        logger.warning("Dixon-Coles not fitted, falling back to Poisson")
        return predict_match_poisson(home_team, away_team)