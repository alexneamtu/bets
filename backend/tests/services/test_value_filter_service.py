"""Tests for value_filter_service."""

from unittest.mock import MagicMock

from app.services.value_filter_service import (
    MatchResearchSummary,
    calculate_edge,
    calculate_implied_probability,
    calculate_potential_win,
    calculate_profit,
    calculate_research_adjustment,
    extract_research_summary,
)


class TestCalculations:
    """Test basic calculation functions."""

    def test_implied_probability_even_odds(self):
        """2.0 odds implies 50% probability."""
        assert calculate_implied_probability(2.0) == 0.5

    def test_implied_probability_favorite(self):
        """1.5 odds implies ~67% probability."""
        result = calculate_implied_probability(1.5)
        assert abs(result - 0.6667) < 0.001

    def test_implied_probability_underdog(self):
        """4.0 odds implies 25% probability."""
        assert calculate_implied_probability(4.0) == 0.25

    def test_calculate_edge_positive(self):
        """Model says 60% but odds imply 50% = +10% edge."""
        result = calculate_edge(0.60, 0.50)
        assert abs(result - 0.10) < 0.0001

    def test_calculate_edge_negative(self):
        """Model says 40% but odds imply 50% = -10% edge."""
        result = calculate_edge(0.40, 0.50)
        assert abs(result - (-0.10)) < 0.0001

    def test_calculate_edge_zero(self):
        """Equal probabilities = 0 edge."""
        assert calculate_edge(0.50, 0.50) == 0.0

    def test_calculate_potential_win(self):
        """10 RON at 2.5 odds = 25 RON potential."""
        assert calculate_potential_win(10.0, 2.5) == 25.0

    def test_calculate_profit_won(self):
        """10 RON at 2.5 odds won = 15 RON profit."""
        assert calculate_profit(10.0, 2.5, won=True) == 15.0

    def test_calculate_profit_lost(self):
        """10 RON lost = -10 RON profit."""
        assert calculate_profit(10.0, 2.5, won=False) == -10.0


class TestExtractResearchSummary:
    """Test research summary extraction."""

    def test_empty_research(self):
        """None research returns empty summary."""
        summary = extract_research_summary(None, "Home FC", "Away FC")
        assert summary.tipster_prediction is None
        assert summary.tipster_count == 0
        assert summary.negative_news_home == 0
        assert summary.negative_news_away == 0

    def test_extracts_tipster_consensus(self):
        """Should extract tipster consensus when majority agrees."""
        research = MagicMock()
        research.tipster_predictions = [
            MagicMock(prediction="Home Win", confidence="high"),
            MagicMock(prediction="Home Win", confidence="medium"),
            MagicMock(prediction="Away Win", confidence="low"),
        ]
        research.news_items = []
        research.key_factors = []

        summary = extract_research_summary(research, "Team A", "Team B")
        assert summary.tipster_prediction == "Home"
        assert summary.tipster_count == 3
        assert summary.tipster_confidence == "high"

    def test_no_consensus_when_split(self):
        """Should not set prediction when votes are split."""
        research = MagicMock()
        research.tipster_predictions = [
            MagicMock(prediction="Home Win", confidence="medium"),
            MagicMock(prediction="Away Win", confidence="medium"),
        ]
        research.news_items = []
        research.key_factors = []

        summary = extract_research_summary(research, "Team A", "Team B")
        assert summary.tipster_prediction is None  # No clear majority
        assert summary.tipster_count == 2

    def test_extracts_negative_news_home(self):
        """Should count negative news for home team."""
        research = MagicMock()
        research.tipster_predictions = []
        research.news_items = [
            MagicMock(
                sentiment="negative",
                category="injury",
                headline="Arsenal star player injured",
            ),
            MagicMock(
                sentiment="negative",
                category="suspension",
                headline="Arsenal captain suspended",
            ),
        ]
        research.key_factors = []

        summary = extract_research_summary(research, "Arsenal", "Chelsea")
        assert summary.negative_news_home == 2
        assert summary.negative_news_away == 0

    def test_extracts_negative_news_away(self):
        """Should count negative news for away team."""
        research = MagicMock()
        research.tipster_predictions = []
        research.news_items = [
            MagicMock(
                sentiment="negative",
                category="injury",
                headline="Liverpool midfielder out for weeks",
            ),
        ]
        research.key_factors = []

        # Using distinct team names to avoid substring matching issues
        summary = extract_research_summary(research, "Manchester United", "Liverpool")
        assert summary.negative_news_home == 0
        assert summary.negative_news_away == 1

    def test_ignores_positive_news(self):
        """Should not count positive news items."""
        research = MagicMock()
        research.tipster_predictions = []
        research.news_items = [
            MagicMock(
                sentiment="positive",
                category="injury",
                headline="Barcelona player returns from injury",
            ),
        ]
        research.key_factors = []

        summary = extract_research_summary(research, "Barcelona", "Real Madrid")
        assert summary.negative_news_home == 0
        assert summary.negative_news_away == 0


class TestResearchAdjustment:
    """Test research-based probability adjustment."""

    def test_tipster_agrees_boosts_probability(self):
        """Tipsters agreeing should boost probability."""
        research = MatchResearchSummary(
            tipster_prediction="Home",
            tipster_confidence="medium",
            tipster_count=3,
        )
        adjustment, consensus = calculate_research_adjustment("Home", research)
        assert adjustment > 0
        assert consensus == "agrees"

    def test_tipster_disagrees_reduces_probability(self):
        """Tipsters disagreeing should reduce probability."""
        research = MatchResearchSummary(
            tipster_prediction="Away",
            tipster_confidence="medium",
            tipster_count=3,
        )
        adjustment, consensus = calculate_research_adjustment("Home", research)
        assert adjustment < 0
        assert consensus == "disagrees"

    def test_high_confidence_extra_boost(self):
        """High confidence should add extra boost."""
        research_high = MatchResearchSummary(
            tipster_prediction="Home",
            tipster_confidence="high",
            tipster_count=3,
        )
        research_medium = MatchResearchSummary(
            tipster_prediction="Home",
            tipster_confidence="medium",
            tipster_count=3,
        )
        adjustment_high, _ = calculate_research_adjustment("Home", research_high)
        adjustment_medium, _ = calculate_research_adjustment("Home", research_medium)
        assert adjustment_high > adjustment_medium

    def test_negative_news_penalizes_home(self):
        """Negative news about home team should penalize home bet."""
        research = MatchResearchSummary(
            negative_news_home=2,
            negative_news_away=0,
            tipster_count=0,
        )
        adjustment, consensus = calculate_research_adjustment("Home", research)
        assert adjustment < 0
        assert consensus == "neutral"

    def test_negative_news_penalizes_away(self):
        """Negative news about away team should penalize away bet."""
        research = MatchResearchSummary(
            negative_news_home=0,
            negative_news_away=2,
            tipster_count=0,
        )
        adjustment, consensus = calculate_research_adjustment("Away", research)
        assert adjustment < 0

    def test_no_adjustment_when_no_research(self):
        """Empty research should give no adjustment."""
        research = MatchResearchSummary()
        adjustment, consensus = calculate_research_adjustment("Home", research)
        assert adjustment == 0
        assert consensus == "neutral"

    def test_insufficient_tipsters_no_consensus(self):
        """Less than 2 tipsters should not affect consensus."""
        research = MatchResearchSummary(
            tipster_prediction="Home",
            tipster_count=1,  # Only 1 tipster
        )
        adjustment, consensus = calculate_research_adjustment("Home", research)
        assert adjustment == 0  # No adjustment for single tipster
        assert consensus == "neutral"
