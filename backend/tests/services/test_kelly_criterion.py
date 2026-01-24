"""Tests for Kelly Criterion stake calculation."""

import pytest

from app.services.daily_pick_service import calculate_kelly_stake


class TestKellyCriterion:
    """Test Kelly Criterion stake sizing."""

    def test_kelly_positive_ev(self):
        """Positive EV should return positive stake."""
        stake = calculate_kelly_stake(
            probability=0.60,
            odds=2.0,
            bankroll=1000.0,
            kelly_fraction=0.25,
        )
        assert stake > 0
        assert stake <= 50  # Max 5% of bankroll

    def test_kelly_negative_ev(self):
        """Negative EV should return 0 stake."""
        stake = calculate_kelly_stake(
            probability=0.30,
            odds=2.0,  # Implied prob = 50%, model says 30%
            bankroll=1000.0,
            kelly_fraction=0.25,
        )
        assert stake == 0

    def test_kelly_break_even(self):
        """Break-even odds should return 0 stake."""
        stake = calculate_kelly_stake(
            probability=0.50,
            odds=2.0,  # Exactly break-even
            bankroll=1000.0,
            kelly_fraction=0.25,
        )
        assert stake == 0

    def test_kelly_respects_max(self):
        """Kelly should never exceed max stake percentage."""
        stake = calculate_kelly_stake(
            probability=0.90,  # Very confident
            odds=2.0,
            bankroll=1000.0,
            kelly_fraction=1.0,  # Full Kelly
            max_stake_percent=0.05,
        )
        assert stake <= 50  # 5% of 1000

    def test_kelly_fractional(self):
        """Quarter Kelly should be 1/4 of full Kelly."""
        full_kelly = calculate_kelly_stake(
            probability=0.60,
            odds=2.0,
            bankroll=1000.0,
            kelly_fraction=1.0,
            max_stake_percent=1.0,  # No cap for this test
        )
        quarter_kelly = calculate_kelly_stake(
            probability=0.60,
            odds=2.0,
            bankroll=1000.0,
            kelly_fraction=0.25,
            max_stake_percent=1.0,  # No cap for this test
        )
        assert abs(quarter_kelly - full_kelly * 0.25) < 0.01

    def test_kelly_invalid_probability(self):
        """Invalid probability should return 0."""
        assert calculate_kelly_stake(0.0, 2.0, 1000.0) == 0
        assert calculate_kelly_stake(1.0, 2.0, 1000.0) == 0
        assert calculate_kelly_stake(-0.1, 2.0, 1000.0) == 0
        assert calculate_kelly_stake(1.1, 2.0, 1000.0) == 0

    def test_kelly_invalid_odds(self):
        """Invalid odds should return 0."""
        assert calculate_kelly_stake(0.60, 1.0, 1000.0) == 0
        assert calculate_kelly_stake(0.60, 0.5, 1000.0) == 0

    def test_kelly_large_edge(self):
        """Large edge with reasonable odds."""
        stake = calculate_kelly_stake(
            probability=0.70,  # 70% chance
            odds=1.8,  # Implies ~56% chance, 14% edge
            bankroll=1000.0,
            kelly_fraction=0.25,
        )
        assert stake > 0
        assert stake <= 50  # Still respects max

    def test_kelly_small_bankroll(self):
        """Small bankroll should return proportionally small stake."""
        stake = calculate_kelly_stake(
            probability=0.60,
            odds=2.0,
            bankroll=100.0,
            kelly_fraction=0.25,
        )
        assert stake <= 5  # Max 5% of 100
