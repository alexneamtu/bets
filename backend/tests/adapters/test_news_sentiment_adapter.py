"""Tests for news sentiment adapter."""

import pytest
from datetime import datetime, timezone

from app.adapters.news_sentiment_adapter import (
    fetch_match_research,
    extract_category,
    extract_sentiment,
    calculate_consensus,
)
from app.models.match import NewsItem, TipsterPrediction


class TestExtractCategory:
    def test_injury_keywords(self):
        assert extract_category("Player ruled out with injury") == "injury"
        assert extract_category("Striker sidelined") == "injury"

    def test_lineup_keywords(self):
        assert extract_category("Starting XI announced") == "lineup"
        assert extract_category("Coach confirms lineup") == "lineup"

    def test_form_keywords(self):
        assert extract_category("Team on winning streak") == "form"
        assert extract_category("Unbeaten in 5 games") == "form"

    def test_suspension_keywords(self):
        assert extract_category("Player suspended after red card") == "suspension"

    def test_default_general(self):
        assert extract_category("Match preview") == "general"


class TestExtractSentiment:
    def test_negative_keywords(self):
        assert extract_sentiment("Player injured and out") == "negative"
        assert extract_sentiment("Team struggling badly") == "negative"

    def test_positive_keywords(self):
        assert extract_sentiment("Star player returns fit") == "positive"
        assert extract_sentiment("Team confident and strong") == "positive"

    def test_default_neutral(self):
        assert extract_sentiment("Match scheduled for Sunday") == "neutral"


class TestCalculateConsensus:
    def test_clear_majority(self):
        tips = [
            TipsterPrediction(source="A", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="B", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="C", prediction="Draw", reasoning=""),
        ]
        assert "Home Win" in calculate_consensus(tips)
        assert "2/3" in calculate_consensus(tips)

    def test_mixed_opinions(self):
        tips = [
            TipsterPrediction(source="A", prediction="Home Win", reasoning=""),
            TipsterPrediction(source="B", prediction="Draw", reasoning=""),
            TipsterPrediction(source="C", prediction="Away Win", reasoning=""),
        ]
        result = calculate_consensus(tips)
        assert "Mixed" in result or "split" in result.lower()

    def test_empty_tips(self):
        assert calculate_consensus([]) == "No predictions available"


class TestFetchMatchResearch:
    @pytest.mark.asyncio
    async def test_returns_match_research(self):
        result = await fetch_match_research(1, "FCSB", "CFR Cluj")

        assert result.match_id == 1
        assert result.home_team == "FCSB"
        assert result.away_team == "CFR Cluj"
        assert isinstance(result.news_items, list)
        assert isinstance(result.tipster_predictions, list)
        assert isinstance(result.fetched_at, datetime)
