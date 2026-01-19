from typing import Any, Dict

from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.main import app


# Mock user for testing
def mock_get_current_user() -> Dict[str, Any]:
    return {"sub": "test_user_id", "email": "test@example.com"}


# Override the auth dependency for tests
app.dependency_overrides[get_current_user] = mock_get_current_user

client = TestClient(app)


class TestAPIEndpoints:
    def test_root_endpoint(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data

    def test_get_matches(self):
        response = client.get("/api/matches")
        assert response.status_code == 200
        data = response.json()
        assert "matches" in data
        assert len(data["matches"]) > 0

    def test_analyze_match_valid(self):
        response = client.post("/api/analyze/1")
        assert response.status_code == 200
        data = response.json()
        assert "match_id" in data
        assert "prediction" in data
        assert "recommendation" in data

    def test_analyze_match_invalid_id(self):
        # Should handle invalid match ID gracefully
        response = client.post("/api/analyze/999")
        assert response.status_code == 404

    def test_analyze_match_negative_id(self):
        response = client.post("/api/analyze/-1")
        # Should validate input (currently 404 or 422 depending on Pydantic config and implementation)
        # 422 for path param validation failure, 404 if it passes param validation but not found logic
        assert response.status_code in [404, 422]


class TestResearchEndpoint:
    def test_get_match_research(self):
        response = client.get("/api/matches/1/research")
        assert response.status_code == 200
        data = response.json()
        assert "match_id" in data
        assert "news_items" in data
        assert "tipster_predictions" in data
        assert "consensus" in data
        assert "key_factors" in data

    def test_get_match_research_invalid_id(self):
        response = client.get("/api/matches/999/research")
        assert response.status_code == 404
