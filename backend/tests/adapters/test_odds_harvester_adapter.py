"""Tests for odds_harvester_adapter integration"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.odds_harvester_adapter import (
    ROMANIAN_TEAMS,
    clear_scraping_service,
    generate_mock_matches,
    get_matches,
    set_scraping_service,
)
from app.models.match import Match


@pytest.fixture(autouse=True)
def reset_service():
    """Reset scraping service before each test"""
    clear_scraping_service()
    yield
    clear_scraping_service()


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.load_tennis_from_cache")
@patch("app.adapters.odds_harvester_adapter.load_matches_from_cache")
async def test_get_matches_returns_empty_when_service_not_configured(
    mock_load_cache: MagicMock, mock_load_tennis: MagicMock
):
    """Should return empty list when no service configured and no cache"""
    mock_load_cache.return_value = ([], None)  # No cached data
    mock_load_tennis.return_value = ([], None)  # No cached tennis data
    matches = await get_matches()

    # Without service or cache, returns empty list (no mock data)
    assert matches == []


@pytest.mark.asyncio
async def test_get_matches_uses_scraping_service_when_configured():
    """Should use ScrapingService when properly configured"""
    mock_service = AsyncMock()
    mock_response = MagicMock()
    mock_response.matches = [
        {
            "match_id": 1,
            "home_team": "FCSB",
            "away_team": "CFR Cluj",
            "home_win_odds": 2.50,
            "draw_odds": 3.20,
            "away_win_odds": 2.80,
            "kickoff": datetime.now(timezone.utc).isoformat(),
            "league": "Liga 1",
        }
    ]
    mock_response.metadata = MagicMock()
    mock_response.metadata.data_source = "scraped"
    mock_response.metadata.freshness = "fresh"
    mock_response.metadata.minutes_old = 0
    mock_service.get_matches.return_value = mock_response

    set_scraping_service(mock_service)

    matches = await get_matches()

    mock_service.get_matches.assert_called_once()
    assert len(matches) == 1
    assert matches[0].home_team == "FCSB"
    assert matches[0].away_team == "CFR Cluj"
    assert float(matches[0].odds.home_win) == 2.50
    assert float(matches[0].odds.draw) == 3.20
    assert float(matches[0].odds.away_win) == 2.80


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.load_tennis_from_cache")
@patch("app.adapters.odds_harvester_adapter.load_matches_from_cache")
async def test_get_matches_returns_empty_on_service_error(
    mock_load_cache: MagicMock, mock_load_tennis: MagicMock
):
    """Should return empty list when service raises exception and no cache"""
    mock_load_cache.return_value = ([], None)  # No cached data
    mock_load_tennis.return_value = ([], None)  # No cached tennis data
    mock_service = AsyncMock()
    mock_service.get_matches.side_effect = Exception("Service error")

    set_scraping_service(mock_service)

    matches = await get_matches()

    # Without cache fallback, returns empty list (no mock data)
    assert matches == []


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.load_tennis_from_cache")
@patch("app.adapters.odds_harvester_adapter.load_matches_from_cache")
async def test_get_matches_returns_empty_when_service_returns_empty(
    mock_load_cache: MagicMock, mock_load_tennis: MagicMock
):
    """Should return empty list when service returns no matches and no cache"""
    mock_load_cache.return_value = ([], None)  # No cached data
    mock_load_tennis.return_value = ([], None)  # No cached tennis data
    mock_service = AsyncMock()
    mock_response = MagicMock()
    mock_response.matches = []
    mock_service.get_matches.return_value = mock_response

    set_scraping_service(mock_service)

    matches = await get_matches()

    # Without cache fallback, returns empty list (no mock data)
    assert matches == []


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.load_tennis_from_cache")
@patch("app.adapters.odds_harvester_adapter.load_matches_from_cache")
async def test_clear_scraping_service_stops_using_service(
    mock_load_cache: MagicMock, mock_load_tennis: MagicMock
):
    """Should stop using service after clearing it"""
    mock_load_cache.return_value = ([], None)  # No cached data
    mock_load_tennis.return_value = ([], None)  # No cached tennis data
    mock_service = AsyncMock()
    set_scraping_service(mock_service)

    clear_scraping_service()

    matches = await get_matches()

    mock_service.get_matches.assert_not_called()
    # Without service or cache, returns empty list
    assert matches == []


def test_generate_mock_matches_creates_valid_matches():
    """Should generate valid mock matches"""
    matches = generate_mock_matches(count=5)

    assert len(matches) == 5

    for match in matches:
        assert isinstance(match, Match)
        assert match.home_team in ROMANIAN_TEAMS
        assert match.away_team in ROMANIAN_TEAMS
        assert match.home_team != match.away_team
        assert match.odds is not None
        assert float(match.odds.home_win) > 1.0
        assert float(match.odds.draw) > 1.0
        assert float(match.odds.away_win) > 1.0


def test_generate_mock_matches_creates_default_count():
    """Should generate default count when count is 0"""
    from app.config import settings

    matches = generate_mock_matches(count=0)

    assert len(matches) == settings.mock_match_count


def test_generate_mock_matches_handles_team_reuse():
    """Should reuse teams when generating more matches than teams allow"""
    team_count = len(ROMANIAN_TEAMS)
    matches = generate_mock_matches(count=team_count)

    assert len(matches) == team_count

    for match in matches:
        assert match.home_team != match.away_team


@pytest.mark.asyncio
async def test_get_matches_converts_response_correctly():
    """Should correctly convert ScrapingService response to Match models"""
    mock_service = AsyncMock()
    mock_response = MagicMock()
    mock_response.matches = [
        {
            "match_id": 42,
            "home_team": "Rapid București",
            "away_team": "Dinamo București",
            "home_win_odds": 1.85,
            "draw_odds": 3.50,
            "away_win_odds": 4.20,
            "kickoff": "2026-01-20T18:00:00+00:00",
            "league": "Liga 1",
        },
        {
            "match_id": 43,
            "home_team": "Universitatea Craiova",
            "away_team": "Sepsi OSK",
            "home_win_odds": 2.10,
            "draw_odds": 3.30,
            "away_win_odds": 3.40,
            "kickoff": "2026-01-21T20:30:00+00:00",
            "league": "Liga 1",
        },
    ]
    mock_response.metadata = MagicMock()
    mock_response.metadata.data_source = "database"
    mock_response.metadata.freshness = "stale"
    mock_response.metadata.minutes_old = 45
    mock_service.get_matches.return_value = mock_response

    set_scraping_service(mock_service)

    matches = await get_matches()

    assert len(matches) == 2
    assert matches[0].id == 42
    assert matches[0].home_team == "Rapid București"
    assert matches[0].away_team == "Dinamo București"
    assert matches[1].id == 43
    assert matches[1].league == "Liga 1"
