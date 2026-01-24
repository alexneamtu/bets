"""Service for sending Telegram notifications."""

import logging
import math
from datetime import date
from typing import Any, Optional

from telegram import Bot
from telegram.error import TelegramError

from app.config import settings
from app.constants import (
    MIN_TENNIS_EDGE_PERCENT,
    RECOMMENDED_TICKET_STAKE_RON,
    SYSTEM_BET_STAKE_PER_COMBO_RON,
)
from app.models.match import TennisValueBetResponse
from app.services.value_filter_service import ValueBet

logger = logging.getLogger(__name__)


def _calculate_combinations(n: int, k: int) -> int:
    """Calculate n choose k (combinations)."""
    if k > n or k < 0:
        return 0
    return math.factorial(n) // (math.factorial(k) * math.factorial(n - k))


def _generate_ticket_recommendation(value_bets: list[ValueBet]) -> str:
    """Generate a playable ticket recommendation from value bets."""
    if len(value_bets) < 2:
        return ""

    # Sort by edge (highest confidence first)
    sorted_bets = sorted(value_bets, key=lambda x: x.edge_percent, reverse=True)

    # Take top 3 for recommended accumulator
    top_picks = sorted_bets[:3]
    combined_odds = 1.0
    for bet in top_picks:
        combined_odds *= bet.odds

    # Calculate stake and potential win
    ticket_stake = RECOMMENDED_TICKET_STAKE_RON
    potential_win = ticket_stake * combined_odds

    # Build ticket message
    ticket = "\n<b>🎫 RECOMMENDED TICKET</b>\n"
    ticket += "<i>Top 3 Accumulator (best win chance)</i>\n"
    ticket += "─" * 25 + "\n"

    for bet in top_picks:
        # Determine bet type for Superbet format
        if bet.best_bet == "Home":
            bet_code = "1"
        elif bet.best_bet == "Away":
            bet_code = "2"
        else:
            bet_code = "X"

        ticket += f"  {bet.home_team} vs {bet.away_team}\n"
        ticket += f"  ➤ <b>{bet_code}</b> @ {bet.odds:.2f} (edge: {bet.edge_percent:.0f}%)\n"

    ticket += "─" * 25 + "\n"
    ticket += f"<b>Combined odds:</b> {combined_odds:.2f}\n"
    ticket += f"<b>Stake:</b> {ticket_stake} RON → <b>Win: {potential_win:.0f} RON</b>\n"

    # Add 2/5 system alternative if 5+ bets
    if len(sorted_bets) >= 5:
        top5 = sorted_bets[:5]
        num_combos = _calculate_combinations(5, 2)
        system_stake_per_combo = SYSTEM_BET_STAKE_PER_COMBO_RON
        total_system_stake = system_stake_per_combo * num_combos

        # Calculate estimated average odds for 2-fold combos
        # (avg_odds)² approximates the average combined odds for any 2-pick combo
        avg_odds = sum(bet.odds for bet in top5) / len(top5)
        estimated_combo_odds = avg_odds * avg_odds

        # Estimated potential win if one 2-fold combo hits
        # Each winning combo pays: stake_per_combo × (odds1 × odds2)
        alt_potential_win = system_stake_per_combo * estimated_combo_odds * num_combos

        ticket += "\n<b>📊 ALTERNATIVE: 2/5 System</b>\n"
        ticket += "<i>Win if ANY 2 of top 5 picks hit</i>\n"
        ticket += "─" * 25 + "\n"

        for bet in top5:
            if bet.best_bet == "Home":
                bet_code = "1"
            elif bet.best_bet == "Away":
                bet_code = "2"
            else:
                bet_code = "X"
            ticket += f"  {bet.home_team} vs {bet.away_team}\n"
            ticket += f"  ➤ <b>{bet_code}</b> @ {bet.odds:.2f} (edge: {bet.edge_percent:.0f}%)\n"

        ticket += "─" * 25 + "\n"
        ticket += f"<b>Avg combo odds:</b> {estimated_combo_odds:.2f}\n"
        ticket += (
            f"<b>Stake:</b> {total_system_stake} RON → <b>Win: {alt_potential_win:.0f} RON</b>\n"
        )
        ticket += f"<i>({num_combos} combos × {system_stake_per_combo} RON)</i>\n"

    return ticket


class TelegramService:
    """Service for sending betting notifications to Telegram."""

    def __init__(self) -> None:
        self.bot = Bot(token=settings.telegram_bot_token) if settings.telegram_bot_token else None
        self.chat_id = settings.telegram_chat_id

    async def send_message(self, message: str) -> bool:
        """Send a message to the configured chat."""
        if not self.bot or not self.chat_id:
            logger.warning("Telegram not configured, skipping message")
            return False

        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode="HTML",
            )
            logger.info("Telegram message sent successfully")
            return True
        except TelegramError as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    async def send_daily_value_bets(
        self,
        value_bets: list[ValueBet],
        target_date: date,
        yesterday_summary: Optional[dict[str, Any]] = None,
        tennis_value_bets: Optional[list[TennisValueBetResponse]] = None,
    ) -> bool:
        """Send daily value bets notification."""
        message = f"<b>🎯 Value Bets ({target_date.strftime('%b %d')})</b>\n"

        # Combine football and tennis into unified list
        # Only include tennis if edge is comparable (>= min football edge or >= MIN_TENNIS_EDGE_PERCENT)
        min_edge = (
            min((b.edge_percent for b in value_bets), default=MIN_TENNIS_EDGE_PERCENT)
            if value_bets
            else MIN_TENNIS_EDGE_PERCENT
        )
        min_edge = max(min_edge, MIN_TENNIS_EDGE_PERCENT)

        # Create unified bet list with sport indicator
        unified_bets: list[dict[str, Any]] = []

        for bet in value_bets:
            unified_bets.append(
                {
                    "sport": "football",
                    "icon": "⚽",
                    "home": bet.home_team,
                    "away": bet.away_team,
                    "bet_code": (
                        "1" if bet.best_bet == "Home" else ("2" if bet.best_bet == "Away" else "X")
                    ),
                    "odds": bet.odds,
                    "edge": bet.edge_percent,
                    "kickoff": (
                        bet.kickoff.strftime("%H:%M") if hasattr(bet.kickoff, "strftime") else ""
                    ),
                    "news": bet.news_summary,
                    "original": bet,
                }
            )

        if tennis_value_bets:
            for tb in tennis_value_bets:
                if tb.edge_percent >= min_edge:
                    unified_bets.append(
                        {
                            "sport": "tennis",
                            "icon": "🎾",
                            "home": tb.player1,
                            "away": tb.player2,
                            "bet_code": "1" if tb.best_bet == "Player 1" else "2",
                            "odds": tb.odds,
                            "edge": tb.edge_percent,
                            "kickoff": "",
                            "news": None,
                            "original": tb,
                        }
                    )

        # Sort by edge descending
        unified_bets.sort(key=lambda x: x["edge"], reverse=True)

        if unified_bets:
            # Add recommended playable ticket at the top (football only for now)
            ticket_recommendation = _generate_ticket_recommendation(value_bets)
            if ticket_recommendation:
                message += ticket_recommendation

            # Add separator and all bets
            message += "\n" + "─" * 25 + "\n"
            message += "<b>ALL VALUE BETS</b>\n\n"

            for i, item in enumerate(unified_bets, 1):
                kickoff_str = f" ({item['kickoff']})" if item["kickoff"] else ""
                message += (
                    f"<b>{i}.</b> {item['icon']} {item['home']} vs {item['away']}{kickoff_str}\n"
                )
                message += (
                    f"   {item['bet_code']} @ {item['odds']:.2f} | Edge: {item['edge']:.0f}%\n"
                )

                if item["news"]:
                    summary = item["news"][:80] + "..." if len(item["news"]) > 80 else item["news"]
                    message += f"   <i>{summary}</i>\n"

                message += "\n"
        else:
            message += "\nNo value bets found today.\n"

        # Add yesterday's summary if available
        if yesterday_summary:
            won = yesterday_summary.get("won", 0)
            total = yesterday_summary.get("total", 0)
            profit = yesterday_summary.get("profit_ron", 0)
            sign = "+" if profit >= 0 else ""
            message += f"\n📈 Yesterday: {won}/{total} won ({sign}{profit:.0f} RON)"

        return await self.send_message(message)

    async def send_daily_picks(
        self,
        target_date: date,
        best_bet: dict[str, Any],
        alternative: dict[str, Any],
    ) -> bool:
        """Send daily picks notification with simplified format."""
        message = f"<b>🎯 Today's Picks ({target_date.strftime('%b %d')})</b>\n\n"

        # Best Bet ticket
        if best_bet.get("selections"):
            desc = best_bet.get("description", "Top 3 Accumulator")
            message += "<b>🏆 BEST BET</b>\n"
            message += f"<i>{desc}</i>\n"
            message += "─" * 25 + "\n"

            for sel in best_bet["selections"]:
                home = sel.get("home_team", "")
                away = sel.get("away_team", "")
                bet_code = sel.get("bet_code", "")
                odds = sel.get("odds", 1.0)
                prob = sel.get("model_probability", 0.5)

                message += f"  {home} vs {away}\n"
                message += f"  ➤ <b>{bet_code}</b> @ {odds:.2f} ({prob:.0%} prob)\n"

            combined = best_bet.get("combined_odds", 1.0)
            stake = best_bet.get("stake", 10.0)
            potential = best_bet.get("potential_win", stake * combined)
            combined_prob = best_bet.get("combined_probability", 0)
            ev = best_bet.get("expected_value", 0)

            message += "─" * 25 + "\n"
            message += f"<b>Combined:</b> {combined:.2f} (EV: {ev:.2f})\n"
            if combined_prob > 0:
                message += f"<b>Combined Prob:</b> {combined_prob:.1%}\n"
            message += f"<b>Stake:</b> {stake:.0f} RON → <b>Win: {potential:.0f} RON</b>\n"
        else:
            message += "<b>🏆 BEST BET</b>\n"
            message += "No picks available\n"

        message += "\n"

        # Alternative ticket
        if alternative.get("selections"):
            ticket_type = alternative.get("ticket_type", "accumulator")
            desc = alternative.get("description", "Alternative")
            message += "<b>📊 ALTERNATIVE</b>\n"
            message += f"<i>{desc}</i>\n"
            message += "─" * 25 + "\n"

            for sel in alternative["selections"]:
                home = sel.get("home_team", "")
                away = sel.get("away_team", "")
                bet_code = sel.get("bet_code", "")
                odds = sel.get("odds", 1.0)
                prob = sel.get("model_probability", 0.5)

                message += f"  {home} vs {away}\n"
                message += f"  ➤ <b>{bet_code}</b> @ {odds:.2f} ({prob:.0%} prob)\n"

            combined = alternative.get("combined_odds", 1.0)
            stake = alternative.get("stake", 10.0)
            potential = alternative.get("potential_win", stake * combined)

            message += "─" * 25 + "\n"
            if ticket_type == "system":
                message += f"<b>Avg combo odds:</b> {combined:.2f}\n"
                message += f"<b>Stake:</b> {stake:.0f} RON → <b>Win: {potential:.0f} RON</b>\n"
                message += f"<i>(10 combos × {stake / 10:.0f} RON each)</i>\n"
            else:
                message += f"<b>Combined:</b> {combined:.2f}\n"
                message += f"<b>Stake:</b> {stake:.0f} RON → <b>Win: {potential:.0f} RON</b>\n"
        else:
            message += "<b>📊 ALTERNATIVE</b>\n"
            message += "No picks available\n"

        message += "\n<i>Good luck! 🍀</i>"

        return await self.send_message(message)

    async def send_results_summary(
        self,
        results: list[dict[str, Any]],
        target_date: date,
        monthly_profit: float,
    ) -> bool:
        """Send daily results summary notification."""
        message = f"<b>📊 Results ({target_date.strftime('%b %d')})</b>\n\n"

        total_profit = 0.0
        won_count = 0
        total_count = len(results)

        # Track top 3 for ticket analysis (sorted by edge in original order)
        results_by_edge = sorted(results, key=lambda x: x.get("edge_percent", 0), reverse=True)
        top3_results = results_by_edge[:3] if len(results_by_edge) >= 3 else results_by_edge

        for result in results:
            outcome = result.get("outcome", "")
            home_team = result.get("home_team", "")
            away_team = result.get("away_team", "")
            home_score = result.get("home_score", 0)
            away_score = result.get("away_score", 0)
            best_bet = result.get("best_bet", "")
            odds = result.get("odds", 0)
            profit = result.get("profit_ron", 0)

            total_profit += profit

            if outcome == "won":
                won_count += 1
                emoji = "✅"
                profit_str = f"+{profit:.0f} RON"
            elif outcome == "lost":
                emoji = "❌"
                profit_str = f"{profit:.0f} RON"
            else:
                emoji = "⏸️"
                profit_str = "void"

            # Determine bet code
            if best_bet == "Home":
                bet_code = "1"
            elif best_bet == "Away":
                bet_code = "2"
            else:
                bet_code = "X"

            message += (
                f"{emoji} {home_team} {home_score}-{away_score} {away_team}\n"
                f"   {bet_code} @ {odds:.2f} | {profit_str}\n\n"
            )

        # Calculate ticket performance
        message += "─" * 25 + "\n"
        message += "<b>🎫 TICKET RESULTS</b>\n\n"

        # Top 3 Accumulator analysis
        top3_won = sum(1 for r in top3_results if r.get("outcome") == "won")
        top3_all_won = top3_won == len(top3_results) and len(top3_results) == 3

        if len(top3_results) >= 3:
            combined_odds = 1.0
            for r in top3_results:
                combined_odds *= r.get("odds", 1)

            ticket_stake = RECOMMENDED_TICKET_STAKE_RON
            if top3_all_won:
                ticket_profit = ticket_stake * combined_odds - ticket_stake
                message += "<b>Top 3 Accumulator:</b> ✅ WON!\n"
                message += f"   {top3_won}/3 correct @ {combined_odds:.2f}\n"
                message += f"   <b>+{ticket_profit:.0f} RON profit!</b>\n\n"
            else:
                message += "<b>Top 3 Accumulator:</b> ❌ Lost\n"
                message += f"   {top3_won}/3 correct @ {combined_odds:.2f}\n"
                message += f"   -{ticket_stake} RON\n\n"

        # 2/5 System analysis (if we had 5+ bets)
        if len(results_by_edge) >= 5:
            top5_results = results_by_edge[:5]
            top5_won = sum(1 for r in top5_results if r.get("outcome") == "won")

            num_combos = _calculate_combinations(5, 2)
            system_stake_per_combo = 5
            total_system_stake = system_stake_per_combo * num_combos

            if top5_won >= 2:
                # Calculate winning combinations
                winning_combos = _calculate_combinations(top5_won, 2)
                # Estimate payout (simplified - uses average of winning odds)
                winning_bets = [r for r in top5_results if r.get("outcome") == "won"]
                if len(winning_bets) >= 2:
                    # Calculate actual payout for all winning 2-combos
                    system_payout = 0.0
                    for i in range(len(winning_bets)):
                        for j in range(i + 1, len(winning_bets)):
                            combo_odds = winning_bets[i].get("odds", 1) * winning_bets[j].get(
                                "odds", 1
                            )
                            system_payout += system_stake_per_combo * combo_odds

                    system_profit = system_payout - total_system_stake
                    sign = "+" if system_profit >= 0 else ""
                    message += f"<b>2/5 System:</b> ✅ {top5_won}/5 correct\n"
                    message += f"   {winning_combos} winning combos\n"
                    message += f"   <b>{sign}{system_profit:.0f} RON</b>\n\n"
            else:
                message += f"<b>2/5 System:</b> ❌ {top5_won}/5 correct\n"
                message += "   Need 2+ to win\n"
                message += f"   -{total_system_stake} RON\n\n"

        # Overall Summary
        message += "─" * 25 + "\n"
        win_rate = (won_count / total_count * 100) if total_count > 0 else 0
        sign = "+" if total_profit >= 0 else ""
        monthly_sign = "+" if monthly_profit >= 0 else ""

        message += f"<b>Singles:</b> {won_count}/{total_count} ({win_rate:.0f}%)\n"
        message += f"<b>Day P/L:</b> {sign}{total_profit:.0f} RON\n"
        message += f"<b>Month P/L:</b> {monthly_sign}{monthly_profit:.0f} RON"

        return await self.send_message(message)


# Global instance
_telegram_service: Optional[TelegramService] = None


def get_telegram_service() -> TelegramService:
    """Get or create TelegramService instance."""
    global _telegram_service
    if _telegram_service is None:
        _telegram_service = TelegramService()
    return _telegram_service
