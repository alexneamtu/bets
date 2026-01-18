import pytest
from app.adapters.penaltyblog_adapter import (
    calculate_expected_goals,
    calculate_match_probabilities,
    predict_match,
    validate_probabilities
)

class TestPoissonModel:
    def test_expected_goals_home_advantage(self):
        # FCSB (strong) vs FC Botosani (weak) at home
        home_xg, away_xg = calculate_expected_goals("FCSB", "FC Botoșani")
        assert home_xg > away_xg  # Home team should have advantage
        assert home_xg > 1.0  # Reasonable expectation

    def test_probabilities_sum_to_one(self):
        probs = calculate_match_probabilities(1.5, 1.0)
        total = probs["home_win"] + probs["draw"] + probs["away_win"]
        assert total == pytest.approx(1.0, abs=0.01)

    def test_predict_match_structure(self):
        result = predict_match("FCSB", "CFR Cluj")

        # Check structure
        assert "probabilities" in result
        assert "expected_score" in result
        assert "expected_home_goals" in result

        # Validate probabilities
        probs = result["probabilities"]
        assert validate_probabilities(probs)

    def test_unknown_team_defaults(self):
        # Should handle unknown teams with default strength
        home_xg, away_xg = calculate_expected_goals(
            "Unknown Team", "Another Unknown"
        )
        assert home_xg > 0
        assert away_xg > 0
