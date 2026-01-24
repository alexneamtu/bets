"""Tests for backtest service."""

from datetime import date

import pytest

from app.services.backtest_service import BacktestResult, run_backtest


class TestRunBacktest:
    """Test backtest calculation."""

    def test_backtest_calculates_roi(self):
        """Should calculate correct ROI for mixed results."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
        ]

        result = run_backtest(historical_picks)

        assert result.total_bets == 2
        assert result.wins == 1
        assert result.losses == 1
        assert result.total_staked == 20
        assert result.total_returned == 20  # Won 1 @ 2.0 = 20, lost 1 = 0
        assert result.roi == 0.0  # Break even

    def test_backtest_win_rate(self):
        """Should calculate correct win rate."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-03", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
        ]

        result = run_backtest(historical_picks)

        assert result.win_rate == pytest.approx(0.6667, rel=0.01)

    def test_backtest_all_wins(self):
        """All wins should show positive ROI."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 2.5, "stake": 10, "result": "won"},
        ]

        result = run_backtest(historical_picks)

        assert result.wins == 2
        assert result.losses == 0
        assert result.win_rate == 1.0
        assert result.total_staked == 20
        # 10 @ 2.0 = 20, 10 @ 2.5 = 25
        assert result.total_returned == 45
        assert result.profit == 25
        assert result.roi == 1.25  # 25/20 = 125%

    def test_backtest_all_losses(self):
        """All losses should show -100% ROI."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
        ]

        result = run_backtest(historical_picks)

        assert result.wins == 0
        assert result.losses == 2
        assert result.win_rate == 0.0
        assert result.total_returned == 0
        assert result.profit == -20
        assert result.roi == -1.0  # -100%

    def test_backtest_with_pushes(self):
        """Pushes should return stake."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "push"},
        ]

        result = run_backtest(historical_picks)

        assert result.wins == 1
        assert result.losses == 0
        assert result.pushes == 1
        assert result.total_staked == 20
        # Won: 20, Push returns stake: 10
        assert result.total_returned == 30
        assert result.profit == 10

    def test_backtest_empty_picks(self):
        """Empty picks should return zero results."""
        result = run_backtest([])

        assert result.total_bets == 0
        assert result.wins == 0
        assert result.losses == 0
        assert result.roi == 0
        assert result.win_rate == 0

    def test_backtest_average_odds(self):
        """Should calculate average odds correctly."""
        historical_picks = [
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-02", "best_bet": "1", "odds": 3.0, "stake": 10, "result": "won"},
            {"date": "2026-01-03", "best_bet": "1", "odds": 4.0, "stake": 10, "result": "lost"},
        ]

        result = run_backtest(historical_picks)

        assert result.avg_odds == 3.0  # (2+3+4)/3

    def test_backtest_date_parsing(self):
        """Should correctly parse date range."""
        historical_picks = [
            {"date": "2026-01-05", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
            {"date": "2026-01-01", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "lost"},
            {"date": "2026-01-10", "best_bet": "1", "odds": 2.0, "stake": 10, "result": "won"},
        ]

        result = run_backtest(historical_picks)

        assert result.start_date == date(2026, 1, 1)
        assert result.end_date == date(2026, 1, 10)


class TestBacktestResult:
    """Test BacktestResult dataclass."""

    def test_str_representation(self):
        """Should produce readable string output."""
        result = BacktestResult(
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            total_bets=10,
            wins=6,
            losses=4,
            pushes=0,
            total_staked=100.0,
            total_returned=130.0,
            profit=30.0,
            roi=0.30,
            win_rate=0.60,
            avg_odds=2.0,
        )

        result_str = str(result)
        assert "2026-01-01" in result_str
        assert "2026-01-31" in result_str
        assert "6W-4L" in result_str
        assert "60.0%" in result_str
        assert "30.0%" in result_str
