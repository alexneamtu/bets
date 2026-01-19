"""Tests for research data models."""

import pytest
from datetime import datetime, timezone

from app.models.match import NewsItem, TipsterPrediction, MatchResearch


class TestNewsItem:
    def test_create_news_item(self):
        item = NewsItem(
            headline="FCSB striker ruled out",
            source="Digisport",
            url="https://example.com/news",
            sentiment="negative",
            category="injury",
        )
        assert item.headline == "FCSB striker ruled out"
        assert item.sentiment == "negative"
        assert item.category == "injury"

    def test_news_item_default_sentiment(self):
        item = NewsItem(
            headline="Match preview",
            source="Sport.ro",
            url="https://example.com",
            category="general",
        )
        assert item.sentiment == "neutral"


class TestTipsterPrediction:
    def test_create_tipster_prediction(self):
        tip = TipsterPrediction(
            source="BettingExpert",
            prediction="Home Win",
            reasoning="Strong home form",
        )
        assert tip.source == "BettingExpert"
        assert tip.prediction == "Home Win"
        assert tip.confidence == "medium"  # default

    def test_tipster_with_confidence(self):
        tip = TipsterPrediction(
            source="Reddit",
            prediction="Draw",
            confidence="high",
            reasoning="Both teams defensive",
        )
        assert tip.confidence == "high"


class TestMatchResearch:
    def test_create_match_research(self):
        research = MatchResearch(
            match_id=1,
            home_team="FCSB",
            away_team="CFR Cluj",
            news_items=[],
            tipster_predictions=[],
            consensus="No consensus",
            key_factors=[],
            fetched_at=datetime.now(timezone.utc),
            cached=False,
        )
        assert research.match_id == 1
        assert research.home_team == "FCSB"
        assert research.cached is False
