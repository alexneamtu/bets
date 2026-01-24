"""Tests for dynamic team rating update service."""

import pytest

from app.services.rating_update_service import calculate_rating_update


class TestCalculateRatingUpdate:
    """Test rating update calculations based on match results."""

    def test_home_win_updates_ratings(self):
        """Home win should boost home attack, away defense weakens."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=2,
                away_score=0,
                home_attack=1.0,
                home_defense=1.0,
                away_attack=1.0,
                away_defense=1.0,
                expected_home=1.5,
                expected_away=1.2,
            )
        )
        # Home scored more than expected (2 > 1.5)
        assert new_home_attack > 1.0
        # Away conceded more than expected (2 > 1.2)
        assert new_away_defense > 1.0  # Higher defense = worse (concedes more)

    def test_away_win_updates_ratings(self):
        """Away win should boost away attack, home defense weakens."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=0,
                away_score=3,
                home_attack=1.0,
                home_defense=1.0,
                away_attack=1.0,
                away_defense=1.0,
                expected_home=1.5,
                expected_away=1.0,
            )
        )
        # Away scored more than expected (3 > 1.0)
        assert new_away_attack > 1.0
        # Home conceded more than expected (3 > 1.5)
        assert new_home_defense > 1.0

    def test_draw_expected_minimal_update(self):
        """Draw matching expectations should have minimal rating changes."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=1,
                away_score=1,
                home_attack=1.0,
                home_defense=1.0,
                away_attack=1.0,
                away_defense=1.0,
                expected_home=1.0,
                expected_away=1.0,
            )
        )
        # Changes should be minimal when actual matches expected
        assert 0.95 < new_home_attack < 1.05
        assert 0.95 < new_home_defense < 1.05
        assert 0.95 < new_away_attack < 1.05
        assert 0.95 < new_away_defense < 1.05

    def test_rating_bounds_upper(self):
        """Ratings should not exceed upper bounds."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=5,
                away_score=0,
                home_attack=2.9,  # Near max
                home_defense=0.4,  # Near min
                away_attack=0.4,
                away_defense=2.9,
                expected_home=2.0,
                expected_away=0.5,
            )
        )
        # Should not exceed bounds
        assert new_home_attack <= 3.0
        assert new_away_defense <= 3.0

    def test_rating_bounds_lower(self):
        """Ratings should not go below lower bounds."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=0,
                away_score=0,
                home_attack=0.35,  # Near min
                home_defense=0.35,
                away_attack=0.35,
                away_defense=0.35,
                expected_home=2.0,
                expected_away=2.0,
            )
        )
        # Should not go below minimum
        assert new_home_attack >= 0.3
        assert new_home_defense >= 0.3
        assert new_away_attack >= 0.3
        assert new_away_defense >= 0.3

    def test_defensive_improvement(self):
        """Clean sheet should improve defense rating (lower is better)."""
        new_home_attack, new_home_defense, new_away_attack, new_away_defense = (
            calculate_rating_update(
                home_score=1,
                away_score=0,
                home_attack=1.0,
                home_defense=1.0,
                away_attack=1.0,
                away_defense=1.0,
                expected_home=1.0,
                expected_away=1.5,  # Expected to concede 1.5 but conceded 0
            )
        )
        # Home defense improved (lower = better)
        assert new_home_defense < 1.0
