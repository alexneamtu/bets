import pytest
from app.adapters.ev_calculator_adapter import (
    expected_value,
    kelly_criterion,
    calculate_ev_and_kelly,
    decimal_to_fractional
)

class TestEVCalculator:
    def test_decimal_to_fractional(self):
        assert decimal_to_fractional(2.0) == 1.0
        assert decimal_to_fractional(3.5) == 2.5

    def test_expected_value_positive(self):
        # Model says 60% win, odds 2.0, bet $100
        # Win: $100, Lose: -$100
        # EV = 0.6 * 100 - 0.4 * 100 = 20
        ev = expected_value(100, 0.6, 2.0)
        assert ev == pytest.approx(20.0)

    def test_expected_value_negative(self):
        # Model says 40% win, odds 2.0, bet $100
        # EV = 0.4 * 100 - 0.6 * 100 = -20
        ev = expected_value(100, 0.4, 2.0)
        assert ev == pytest.approx(-20.0)

    def test_kelly_criterion_positive_ev(self):
        # 60% win, fractional odds 1.0 (decimal 2.0)
        # Kelly = 0.6 - 0.4/1.0 = 0.2 (bet 20% of bankroll)
        fraction = kelly_criterion(0.6, 1.0)
        assert fraction == pytest.approx(0.2)

    def test_kelly_criterion_negative_ev(self):
        # Should return 0 for negative EV
        fraction = kelly_criterion(0.4, 1.0)
        assert fraction == 0.0

    def test_calculate_ev_and_kelly_integration(self):
        result = calculate_ev_and_kelly(
            model_prob=0.6,
            bookmaker_odds=2.5,
            bankroll=1000,
            fractional_kelly=0.25
        )

        assert result["ev"] > 0  # Positive EV
        assert result["recommendation"] == "BET"
        assert result["recommended_bet"] > 0
        assert 0 <= result["kelly_fraction"] <= 1

    def test_invalid_probability_handling(self):
        result = calculate_ev_and_kelly(
            model_prob=1.5,  # Invalid
            bookmaker_odds=2.0,
            bankroll=1000
        )
        assert result["ev"] == 0.0
        assert result["recommendation"] == "SKIP"
