from typing import Any, Dict
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.main import app
from app.models.match import Match, Odds


# Mock user for testing
def mock_get_current_user() -> Dict[str, Any]:
    return {"sub": "test_user_id", "email": "test@example.com"}


# Override the auth dependency for tests
app.dependency_overrides[get_current_user] = mock_get_current_user

client = TestClient(app)


# Test fixture data
TEST_MATCHES = [
    Match(
        id=1,
        home_team="FCSB",
        away_team="CFR Cluj",
        odds=Odds(**{"1": 2.50, "X": 3.20, "2": 2.80}),
        kickoff="2026-01-20T18:00:00+00:00",
        league="Liga 1",
    ),
    Match(
        id=2,
        home_team="Dinamo București",
        away_team="Rapid București",
        odds=Odds(**{"1": 2.10, "X": 3.30, "2": 3.40}),
        kickoff="2026-01-21T20:30:00+00:00",
        league="Liga 1",
    ),
]


class TestAPIEndpoints:
    def test_root_endpoint(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data

    @patch("app.main.get_matches")
    def test_get_matches(self, mock_get_matches: AsyncMock):
        mock_get_matches.return_value = TEST_MATCHES
        response = client.get("/api/matches")
        assert response.status_code == 200
        data = response.json()
        assert "matches" in data
        assert len(data["matches"]) == 2

    @patch("app.main.get_matches")
    def test_analyze_match_valid(self, mock_get_matches: AsyncMock):
        mock_get_matches.return_value = TEST_MATCHES
        response = client.post("/api/analyze/1")
        assert response.status_code == 200
        data = response.json()
        assert "match_id" in data
        assert "prediction" in data
        assert "recommendation" in data

    @patch("app.main.get_matches")
    def test_analyze_match_invalid_id(self, mock_get_matches: AsyncMock):
        mock_get_matches.return_value = TEST_MATCHES
        # Should handle invalid match ID gracefully
        response = client.post("/api/analyze/999")
        assert response.status_code == 404

    def test_analyze_match_negative_id(self):
        response = client.post("/api/analyze/-1")
        # Should validate input (currently 404 or 422 depending on Pydantic config and implementation)
        # 422 for path param validation failure, 404 if it passes param validation but not found logic
        assert response.status_code in [404, 422]


class TestResearchEndpoint:
    @patch("app.main.get_matches")
    def test_get_match_research(self, mock_get_matches: AsyncMock):
        mock_get_matches.return_value = TEST_MATCHES
        response = client.get("/api/matches/1/research")
        assert response.status_code == 200
        data = response.json()
        assert "match_id" in data
        assert "news_items" in data
        assert "tipster_predictions" in data
        assert "consensus" in data
        assert "key_factors" in data

    @patch("app.main.get_matches")
    def test_get_match_research_invalid_id(self, mock_get_matches: AsyncMock):
        mock_get_matches.return_value = TEST_MATCHES
        response = client.get("/api/matches/999/research")
        assert response.status_code == 404
