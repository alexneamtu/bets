"""Tests for odds_harvester_adapter integration"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.odds_harvester_adapter import (
    ROMANIAN_TEAMS,
    generate_mock_matches,
    get_matches,
)
from app.models.match import Match


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.get_session")
async def test_get_matches_returns_empty_when_database_empty(
    mock_get_session: MagicMock,
):
    """Should return empty list when database has no matches"""
    mock_session = AsyncMock()
    mock_repo = AsyncMock()
    mock_repo.load_matches.return_value = ([], None)

    # Create proper async context manager
    mock_context = AsyncMock()
    mock_context.__aenter__.return_value = mock_session
    mock_context.__aexit__.return_value = None
    mock_get_session.return_value = mock_context

    with patch(
        "app.adapters.odds_harvester_adapter.MatchCacheRepository",
        return_value=mock_repo,
    ):
        matches = await get_matches()

    # Without data, returns empty list
    assert matches == []


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.get_session")
async def test_get_matches_loads_from_database(mock_get_session: MagicMock):
    """Should load matches from database"""
    mock_session = AsyncMock()
    mock_repo = AsyncMock()

    # Football matches from database
    mock_repo.load_matches.side_effect = [
        (
            [
                {
                    "match_id": 1,
                    "home_team": "FCSB",
                    "away_team": "CFR Cluj",
                    "home_win_odds": 2.50,
                    "draw_odds": 3.20,
                    "away_win_odds": 2.80,
                    "kickoff": datetime.now(timezone.utc).isoformat(),
                    "league": "Liga 1",
                    "status": "scheduled",
                }
            ],
            {"freshness": "fresh", "minutes_old": 5},
        ),
        ([], None),  # Tennis matches
    ]

    mock_context = AsyncMock()
    mock_context.__aenter__.return_value = mock_session
    mock_context.__aexit__.return_value = None
    mock_get_session.return_value = mock_context

    with patch(
        "app.adapters.odds_harvester_adapter.MatchCacheRepository",
        return_value=mock_repo,
    ):
        matches = await get_matches()

    assert len(matches) == 1
    assert matches[0].home_team == "FCSB"
    assert matches[0].away_team == "CFR Cluj"
    assert float(matches[0].odds.home_win) == 2.50
    assert float(matches[0].odds.draw) == 3.20
    assert float(matches[0].odds.away_win) == 2.80


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.get_session")
async def test_get_matches_returns_empty_on_database_error(
    mock_get_session: MagicMock,
):
    """Should return empty list when database access fails"""
    mock_get_session.side_effect = Exception("Database error")

    matches = await get_matches()

    # On database error, returns empty list
    assert matches == []


@pytest.mark.asyncio
@patch("app.adapters.odds_harvester_adapter.get_session")
async def test_get_matches_loads_both_football_and_tennis(
    mock_get_session: MagicMock,
):
    """Should load both football and tennis matches from database"""
    mock_session = AsyncMock()
    mock_repo = AsyncMock()

    # Football and tennis matches from database
    mock_repo.load_matches.side_effect = [
        (
            [
                {
                    "match_id": 1,
                    "home_team": "FCSB",
                    "away_team": "CFR Cluj",
                    "home_win_odds": 2.50,
                    "draw_odds": 3.20,
                    "away_win_odds": 2.80,
                    "kickoff": datetime.now(timezone.utc).isoformat(),
                    "league": "Liga 1",
                    "status": "scheduled",
                }
            ],
            {"freshness": "fresh", "minutes_old": 5},
        ),
        (
            [
                {
                    "match_id": 1001,
                    "player1": "Player A",
                    "player2": "Player B",
                    "player1_odds": 1.80,
                    "player2_odds": 2.10,
                    "kickoff": datetime.now(timezone.utc).isoformat(),
                    "tournament": "ATP Tour",
                    "status": "scheduled",
                }
            ],
            {"freshness": "fresh", "minutes_old": 5},
        ),
    ]

    mock_context = AsyncMock()
    mock_context.__aenter__.return_value = mock_session
    mock_context.__aexit__.return_value = None
    mock_get_session.return_value = mock_context

    with patch(
        "app.adapters.odds_harvester_adapter.MatchCacheRepository",
        return_value=mock_repo,
    ):
        matches = await get_matches()

    assert len(matches) == 2
    # Check football match
    football = [m for m in matches if m.sport == "football"][0]
    assert football.home_team == "FCSB"
    # Check tennis match
    tennis = [m for m in matches if m.sport == "tennis"][0]
    assert tennis.home_team == "Player A"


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
@patch("app.adapters.odds_harvester_adapter.get_session")
async def test_get_matches_normalizes_status(mock_get_session: MagicMock):
    """Should normalize status from SofaScore format to frontend format"""
    mock_session = AsyncMock()
    mock_repo = AsyncMock()

    # Match with SofaScore status
    mock_repo.load_matches.side_effect = [
        (
            [
                {
                    "match_id": 1,
                    "home_team": "FCSB",
                    "away_team": "CFR Cluj",
                    "home_win_odds": 2.50,
                    "draw_odds": 3.20,
                    "away_win_odds": 2.80,
                    "kickoff": datetime.now(timezone.utc).isoformat(),
                    "league": "Liga 1",
                    "status": "finished",  # SofaScore status
                }
            ],
            {"freshness": "fresh", "minutes_old": 5},
        ),
        ([], None),
    ]

    mock_context = AsyncMock()
    mock_context.__aenter__.return_value = mock_session
    mock_context.__aexit__.return_value = None
    mock_get_session.return_value = mock_context

    with patch(
        "app.adapters.odds_harvester_adapter.MatchCacheRepository",
        return_value=mock_repo,
    ):
        matches = await get_matches()

    assert len(matches) == 1
    # Status should be normalized to "completed"
    assert matches[0].status == "completed"
