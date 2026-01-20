import json
from datetime import date
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.daily_pick_repository import (
    get_daily_pick_by_date,
    get_recent_daily_picks,
    get_track_record_stats,
    save_daily_pick,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def sample_selections() -> list[dict[str, Any]]:
    return [
        {
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "bet_code": "1",
            "odds": 2.10,
            "edge_percent": 12.4,
        },
        {
            "home_team": "Liverpool",
            "away_team": "Man City",
            "bet_code": "2",
            "odds": 1.85,
            "edge_percent": 9.2,
        },
    ]


class TestSaveDailyPick:
    @pytest.mark.asyncio
    async def test_creates_new_daily_pick(
        self, mock_session: AsyncMock, sample_selections: list[dict[str, Any]]
    ) -> None:
        # Mock no existing pick
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        _ = await save_daily_pick(
            session=mock_session,
            pick_date=date(2026, 1, 20),
            best_bet_selections=sample_selections,
            best_bet_odds=3.89,
            best_bet_confidence=0.67,
            alt_selections=sample_selections[:1],
            alt_odds=2.10,
            alt_confidence=0.78,
        )

        mock_session.commit.assert_called_once()
        mock_session.add.assert_called_once()


class TestGetDailyPickByDate:
    @pytest.mark.asyncio
    async def test_returns_pick_for_date(self, mock_session: AsyncMock) -> None:
        mock_pick = MagicMock()
        mock_pick.date = date(2026, 1, 20)
        mock_pick.best_bet_selections = json.dumps([{"home_team": "Arsenal"}])

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_pick
        mock_session.execute.return_value = mock_result

        result = await get_daily_pick_by_date(mock_session, date(2026, 1, 20))

        assert result is not None
        assert result.date == date(2026, 1, 20)


class TestGetRecentDailyPicks:
    @pytest.mark.asyncio
    async def test_returns_limited_picks(self, mock_session: AsyncMock) -> None:
        mock_picks = [MagicMock() for _ in range(7)]

        mock_scalars = MagicMock()
        mock_scalars.all.return_value = mock_picks

        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars

        mock_session.execute.return_value = mock_result

        result = await get_recent_daily_picks(mock_session, limit=7)

        assert len(result) == 7


class TestGetTrackRecordStats:
    @pytest.mark.asyncio
    async def test_calculates_stats_correctly(self, mock_session: AsyncMock) -> None:
        # Mock picks with results
        mock_picks = [
            MagicMock(
                best_bet_result="won",
                best_bet_pnl=38.20,
                best_bet_stake=10.0,
                alt_result="won",
                alt_pnl=19.40,
                alt_stake=10.0,
            ),
            MagicMock(
                best_bet_result="lost",
                best_bet_pnl=-10.0,
                best_bet_stake=10.0,
                alt_result="won",
                alt_pnl=14.70,
                alt_stake=10.0,
            ),
        ]

        mock_scalars = MagicMock()
        mock_scalars.all.return_value = mock_picks

        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars

        mock_session.execute.return_value = mock_result

        stats = await get_track_record_stats(mock_session)

        assert "best_bet" in stats
        assert "alternative" in stats
        assert stats["best_bet"]["total_picks"] == 2
        assert stats["best_bet"]["wins"] == 1
        assert stats["alternative"]["wins"] == 2
