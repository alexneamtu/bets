"""Service for sending Telegram notifications."""

import logging
from datetime import date
from typing import Any, Optional

from telegram import Bot
from telegram.error import TelegramError

from app.config import settings
from app.services.value_filter_service import ValueBet, calculate_potential_win

logger = logging.getLogger(__name__)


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
    ) -> bool:
        """Send daily value bets notification."""
        if not value_bets:
            message = f"<b>Value Bets ({target_date.strftime('%b %d')})</b>\n\n"
            message += "No value bets found today."
        else:
            total_budget = sum(bet.stake_ron for bet in value_bets)
            message = (
                f"<b>Value Bets ({target_date.strftime('%b %d')})</b> "
                f"- Budget: {total_budget:.0f} RON\n\n"
            )

            for i, bet in enumerate(value_bets, 1):
                kickoff_str = bet.kickoff.strftime("%H:%M")
                potential_win = calculate_potential_win(bet.stake_ron, bet.odds)

                message += f"<b>{i}. {bet.home_team} vs {bet.away_team}</b> ({kickoff_str})\n"
                message += f"{bet.best_bet} @ {bet.odds:.2f} | Edge: {bet.edge_percent:.1f}%\n"
                message += f"Stake: {bet.stake_ron:.0f} RON -> Win: {potential_win:.0f} RON\n"

                if bet.news_summary:
                    # Truncate long summaries
                    summary = (
                        bet.news_summary[:100] + "..."
                        if len(bet.news_summary) > 100
                        else bet.news_summary
                    )
                    message += f"Info: {summary}\n"
                elif bet.key_factors:
                    factor = bet.key_factors[0] if bet.key_factors else ""
                    if factor:
                        message += f"Info: {factor}\n"

                message += "\n"

        # Add yesterday's summary if available
        if yesterday_summary:
            won = yesterday_summary.get("won", 0)
            total = yesterday_summary.get("total", 0)
            profit = yesterday_summary.get("profit_ron", 0)
            sign = "+" if profit >= 0 else ""
            message += f"Yesterday: {won}/{total} won ({sign}{profit:.0f} RON)"

        return await self.send_message(message)

    async def send_results_summary(
        self,
        results: list[dict[str, Any]],
        target_date: date,
        monthly_profit: float,
    ) -> bool:
        """Send daily results summary notification."""
        message = f"<b>Results ({target_date.strftime('%b %d')})</b>\n\n"

        total_profit = 0.0
        won_count = 0
        total_count = len(results)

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
                emoji = "[W]"
                profit_str = f"+{profit:.0f} RON"
            elif outcome == "lost":
                emoji = "[L]"
                profit_str = f"{profit:.0f} RON"
            else:
                emoji = "[-]"
                profit_str = "void"

            message += (
                f"{emoji} {home_team} {home_score}-{away_score} {away_team} "
                f"({best_bet} @ {odds:.2f})\n"
            )
            message += f"   {profit_str}\n\n"

        # Summary
        win_rate = (won_count / total_count * 100) if total_count > 0 else 0
        sign = "+" if total_profit >= 0 else ""
        monthly_sign = "+" if monthly_profit >= 0 else ""

        message += f"<b>Record:</b> {won_count}/{total_count} ({win_rate:.0f}%)\n"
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
