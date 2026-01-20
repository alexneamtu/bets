from app.services.daily_pick_service import (
    calculate_ticket_result,
    generate_daily_picks,
)


class TestGenerateDailyPicks:
    def test_selects_best_bet_from_value_bets(self) -> None:
        value_bets = [
            {
                "match_id": 1,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "best_bet": "Home",
                "odds": 2.10,
                "edge_percent": 12.4,
                "model_probability": 0.55,
            },
            {
                "match_id": 2,
                "home_team": "Liverpool",
                "away_team": "Man City",
                "best_bet": "Away",
                "odds": 1.85,
                "edge_percent": 9.2,
                "model_probability": 0.60,
            },
            {
                "match_id": 3,
                "home_team": "Bayern",
                "away_team": "Dortmund",
                "best_bet": "Home",
                "odds": 1.40,
                "edge_percent": 6.5,
                "model_probability": 0.75,
            },
        ]

        best_bet, alternative = generate_daily_picks(value_bets, max_legs=3)

        # Best bet should have highest combined edge
        assert len(best_bet["selections"]) <= 3
        assert best_bet["combined_odds"] > 1.0

        # Alternative should be safer (fewer legs or higher confidence)
        assert len(alternative["selections"]) <= len(best_bet["selections"])

    def test_empty_value_bets_returns_empty_tickets(self) -> None:
        best_bet, alternative = generate_daily_picks([], max_legs=3)

        assert best_bet["selections"] == []
        assert alternative["selections"] == []
        assert best_bet["combined_odds"] == 1.0

    def test_single_value_bet(self) -> None:
        value_bets = [
            {
                "match_id": 1,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "best_bet": "Home",
                "odds": 2.10,
                "edge_percent": 12.4,
                "model_probability": 0.55,
            },
        ]

        best_bet, alternative = generate_daily_picks(value_bets, max_legs=3)

        assert len(best_bet["selections"]) == 1
        assert len(alternative["selections"]) == 1


class TestCalculateTicketResult:
    def test_won_ticket(self) -> None:
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
            {"home_team": "Liverpool", "away_team": "Man City", "bet_code": "2"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 2, "away_score": 1},  # Home win
            ("Liverpool", "Man City"): {"home_score": 1, "away_score": 2},  # Away win
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "won"
        assert legs_won == 2

    def test_lost_ticket(self) -> None:
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 0, "away_score": 1},  # Away win
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "lost"
        assert legs_won == 0

    def test_pending_ticket(self) -> None:
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
        ]
        match_results: dict[tuple[str, str], dict[str, int]] = {}  # No results yet

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "pending"

    def test_draw_bet_won(self) -> None:
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "X"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 1, "away_score": 1},  # Draw
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "won"
        assert legs_won == 1

    def test_partial_results(self) -> None:
        selections = [
            {"home_team": "Arsenal", "away_team": "Chelsea", "bet_code": "1"},
            {"home_team": "Liverpool", "away_team": "Man City", "bet_code": "2"},
        ]
        match_results = {
            ("Arsenal", "Chelsea"): {"home_score": 2, "away_score": 1},  # Home win - correct
            # Liverpool vs Man City not finished
        }

        result, legs_won = calculate_ticket_result(selections, match_results)

        assert result == "pending"
        assert legs_won == 1
