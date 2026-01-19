"""Superbet.ro odds scraper using Playwright"""

import asyncio
import logging
import re
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Callable, TypeVar, cast

from playwright.async_api import Browser, Page, Playwright, async_playwright

from app.config import settings
from app.scrapers.browser_config import get_browser_launch_options
from app.scrapers.exceptions import (
    ScrapingBlockedException,
    ScrapingParseException,
    ScrapingTimeoutException,
)

F = TypeVar("F", bound=Callable[..., Any])

logger = logging.getLogger(__name__)


def retry_on_timeout(max_retries: int = 2, delay: float = 5.0) -> Callable[[F], F]:
    """Decorator to retry function on TimeoutError"""

    def decorator(func: F) -> F:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except TimeoutError as e:
                    last_exception = e
                    if attempt < max_retries:
                        wait_time = delay * (2**attempt)
                        logger.warning(
                            f"Attempt {attempt + 1} timed out, retrying in {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(f"All {max_retries + 1} attempts failed")
            raise ScrapingTimeoutException(
                f"Failed after {max_retries + 1} attempts: {last_exception}"
            )

        return cast(F, wrapper)

    return decorator


class SuperbetScraper:
    """Scrapes odds from Superbet.ro - football and tennis matches"""

    # Updated URLs for current site structure
    SUPERBET_URL = "https://superbet.ro/pariuri-sportive/fotbal/astazi"
    LIGA1_URL = "https://superbet.ro/pariuri-sportive/fotbal/romania/superliga/toate"
    TENNIS_URL = "https://superbet.ro/pariuri-sportive/tenis/astazi"
    TIMEOUT_MS = settings.scraping_timeout * 1000

    # CSS Selectors for current Superbet site (2026)
    SELECTORS = {
        "event_row": ".e2e-event-row",
        "team1": ".e2e-event-team1-name",
        "team2": ".e2e-event-team2-name",
        "time": ".event-time",
        "odds_button": ".odd-offer__odd-button",
        "league_header": ".e2e-event-group-header",
        "league_title": ".sds-section-title__left h2",
    }

    async def scrape_all_football(self) -> list[dict[str, Any]]:
        """Scrape all football matches with 1X2 odds"""
        async with async_playwright() as p:
            browser = await self._launch_browser(p)
            try:
                matches = await self._scrape_with_browser(browser, self.SUPERBET_URL)
                return matches
            finally:
                await browser.close()

    async def scrape_liga1_matches(self) -> list[dict[str, Any]]:
        """Scrape Liga 1 matches only (backward compatibility)"""
        async with async_playwright() as p:
            browser = await self._launch_browser(p)
            try:
                matches = await self._scrape_with_browser(browser, self.LIGA1_URL)
                return matches
            finally:
                await browser.close()

    async def scrape_all_tennis(self) -> list[dict[str, Any]]:
        """Scrape all tennis matches with head-to-head odds"""
        async with async_playwright() as p:
            browser = await self._launch_browser(p)
            try:
                matches = await self._scrape_tennis_with_browser(browser, self.TENNIS_URL)
                return matches
            finally:
                await browser.close()

    async def _scrape_tennis_with_browser(self, browser: Browser, url: str) -> list[dict[str, Any]]:
        """Scrape tennis matches using browser instance"""
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="ro-RO",
            timezone_id="Europe/Bucharest",
        )
        page = await context.new_page()
        try:
            matches = await self._navigate_and_scrape_tennis(page, url)
            return matches
        finally:
            await page.close()
            await context.close()

    @retry_on_timeout(max_retries=settings.scraping_max_retries)
    async def _navigate_and_scrape_tennis(self, page: Page, url: str) -> list[dict[str, Any]]:
        """Navigate to Superbet tennis and scrape matches"""
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=self.TIMEOUT_MS)

            if response is None or response.status != 200:
                raise ScrapingBlockedException(
                    f"Failed to load page: status={response.status if response else 'None'}"
                )

            content = await page.content()
            if "captcha" in content.lower() or "blocked" in content.lower():
                raise ScrapingBlockedException("Captcha or block page detected")

            try:
                await page.wait_for_selector(
                    self.SELECTORS["event_row"], timeout=15000, state="visible"
                )
            except Exception:
                logger.warning("No tennis event rows found on page")
                return []

            matches = await self._scroll_and_collect_tennis_matches(page)
            logger.info(f"Successfully scraped {len(matches)} tennis matches")
            return matches

        except TimeoutError as e:
            raise ScrapingTimeoutException(f"Navigation timed out: {e}")
        except Exception as e:
            if isinstance(
                e,
                (ScrapingBlockedException, ScrapingParseException, ScrapingTimeoutException),
            ):
                raise
            logger.error(f"Unexpected tennis scraping error: {e}")
            raise ScrapingParseException(f"Tennis scraping failed: {e}")

    async def _scroll_and_collect_tennis_matches(self, page: Page) -> list[dict[str, Any]]:
        """Scroll through page and collect tennis matches from virtual scroller"""
        await asyncio.sleep(3)

        all_matches: dict[tuple[str, str], dict[str, Any]] = {}

        # JavaScript to extract tennis matches (only 2 odds - player 1 and player 2)
        extract_js = """
            () => {
                const matches = [];
                const eventRows = document.querySelectorAll('.e2e-event-row');

                eventRows.forEach((row) => {
                    try {
                        const team1Elem = row.querySelector('.e2e-event-team1-name');
                        const team2Elem = row.querySelector('.e2e-event-team2-name');
                        const timeElem = row.querySelector('.event-time');
                        const oddButtons = row.querySelectorAll('.odd-offer__odd-button');

                        // Tennis has only 2 odds (player 1 and player 2)
                        if (!team1Elem || !team2Elem || oddButtons.length < 2) {
                            return;
                        }

                        const player1 = team1Elem.textContent?.trim();
                        const player2 = team2Elem.textContent?.trim();
                        const timeText = timeElem?.textContent?.trim() || '';

                        // Extract first 2 odds
                        const odds = [];
                        oddButtons.forEach((btn, i) => {
                            if (i < 2) {
                                const spans = btn.querySelectorAll('span');
                                if (spans.length >= 2) {
                                    odds.push(parseFloat(spans[1].textContent?.trim()) || 0);
                                }
                            }
                        });

                        if (odds.length < 2 || odds.some(o => o <= 1.0)) {
                            return;
                        }

                        // Find tournament from section header
                        let tournament = 'Unknown';
                        let parent = row.parentElement;
                        while (parent) {
                            const header = parent.querySelector('.sds-section-title__left h2');
                            if (header && header.textContent) {
                                tournament = header.textContent.trim();
                                break;
                            }
                            parent = parent.parentElement;
                        }

                        matches.push({
                            player1: player1,
                            player2: player2,
                            player1_odds: odds[0],
                            player2_odds: odds[1],
                            kickoff: timeText,
                            tournament: tournament,
                            sport: 'tennis'
                        });
                    } catch (e) {
                        // Skip this row
                    }
                });

                return matches;
            }
        """

        for i in range(40):
            await page.evaluate(f"window.scrollTo(0, {i * 400})")
            await asyncio.sleep(0.25)

            visible_matches = await page.evaluate(extract_js)

            for match in visible_matches:
                key = (match["player1"], match["player2"])
                if key not in all_matches:
                    try:
                        self._validate_tennis_odds(match["player1_odds"], match["player2_odds"])
                        match["kickoff"] = self._parse_kickoff_time(match["kickoff"])
                        all_matches[key] = match
                    except (ScrapingParseException, ValueError) as e:
                        logger.debug(f"Skipping invalid tennis match: {e}")
                        continue

        return list(all_matches.values())

    def _validate_tennis_odds(self, player1: float, player2: float) -> None:
        """Validate tennis odds are reasonable"""
        if player1 <= 1.0 or player2 <= 1.0:
            raise ScrapingParseException(f"Invalid tennis odds: p1={player1}, p2={player2}")
        if player1 > 100.0 or player2 > 100.0:
            raise ScrapingParseException(f"Tennis odds too high: p1={player1}, p2={player2}")

    async def _launch_browser(self, playwright: Playwright) -> Browser:
        """Launch browser with configuration"""
        options = get_browser_launch_options()
        return await playwright.chromium.launch(**options)

    async def _scrape_with_browser(self, browser: Browser, url: str) -> list[dict[str, Any]]:
        """Scrape matches using browser instance"""
        # Use lighter stealth - full stealth breaks Vue.js rendering
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="ro-RO",
            timezone_id="Europe/Bucharest",
        )
        page = await context.new_page()
        try:
            matches = await self._navigate_and_scrape(page, url)
            return matches
        finally:
            await page.close()
            await context.close()

    @retry_on_timeout(max_retries=settings.scraping_max_retries)
    async def _navigate_and_scrape(self, page: Page, url: str) -> list[dict[str, Any]]:
        """Navigate to Superbet and scrape matches"""
        try:
            # Use domcontentloaded instead of networkidle (which can timeout)
            response = await page.goto(url, wait_until="domcontentloaded", timeout=self.TIMEOUT_MS)

            if response is None or response.status != 200:
                raise ScrapingBlockedException(
                    f"Failed to load page: status={response.status if response else 'None'}"
                )

            content = await page.content()
            if "captcha" in content.lower() or "blocked" in content.lower():
                raise ScrapingBlockedException("Captcha or block page detected")

            # Wait for event rows to appear
            try:
                await page.wait_for_selector(
                    self.SELECTORS["event_row"], timeout=15000, state="visible"
                )
            except Exception:
                logger.warning("No event rows found on page")
                return []

            # Scroll and collect matches (virtual scroller only renders visible items)
            matches = await self._scroll_and_collect_matches(page)

            logger.info(f"Successfully scraped {len(matches)} matches")
            return matches

        except TimeoutError as e:
            raise ScrapingTimeoutException(f"Navigation timed out: {e}")
        except Exception as e:
            if isinstance(
                e,
                (
                    ScrapingBlockedException,
                    ScrapingParseException,
                    ScrapingTimeoutException,
                ),
            ):
                raise
            logger.error(f"Unexpected scraping error: {e}")
            raise ScrapingParseException(f"Scraping failed: {e}")

    async def _scroll_and_collect_matches(self, page: Page) -> list[dict[str, Any]]:
        """Scroll through page and collect matches from virtual scroller"""
        # Wait for initial content to render
        await asyncio.sleep(3)

        all_matches: dict[tuple[str, str], dict[str, Any]] = {}

        # JavaScript to extract currently visible matches
        extract_js = """
            () => {
                const matches = [];
                const eventRows = document.querySelectorAll('.e2e-event-row');

                eventRows.forEach((row) => {
                    try {
                        const team1Elem = row.querySelector('.e2e-event-team1-name');
                        const team2Elem = row.querySelector('.e2e-event-team2-name');
                        const timeElem = row.querySelector('.event-time');
                        const oddButtons = row.querySelectorAll('.odd-offer__odd-button');

                        if (!team1Elem || !team2Elem || oddButtons.length < 3) {
                            return;
                        }

                        const team1 = team1Elem.textContent?.trim();
                        const team2 = team2Elem.textContent?.trim();
                        const timeText = timeElem?.textContent?.trim() || '';

                        // Extract odds from buttons
                        const odds = [];
                        oddButtons.forEach((btn, i) => {
                            if (i < 3) {
                                const spans = btn.querySelectorAll('span');
                                if (spans.length >= 2) {
                                    odds.push(parseFloat(spans[1].textContent?.trim()) || 0);
                                }
                            }
                        });

                        if (odds.length < 3 || odds.some(o => o <= 1.0)) {
                            return;
                        }

                        // Find league from section header
                        let league = 'Unknown';
                        let parent = row.parentElement;
                        while (parent) {
                            const header = parent.querySelector('.sds-section-title__left h2');
                            if (header && header.textContent.includes(' - ')) {
                                league = header.textContent.trim();
                                break;
                            }
                            parent = parent.parentElement;
                        }

                        matches.push({
                            home_team: team1,
                            away_team: team2,
                            home_win_odds: odds[0],
                            draw_odds: odds[1],
                            away_win_odds: odds[2],
                            kickoff: timeText,
                            league: league
                        });
                    } catch (e) {
                        // Skip this row
                    }
                });

                return matches;
            }
        """

        # Scroll through page collecting matches at each position
        # Page can be ~10000px tall, scroll in 400px increments
        for i in range(40):
            await page.evaluate(f"window.scrollTo(0, {i * 400})")
            await asyncio.sleep(0.25)

            # Extract visible matches at this scroll position
            visible_matches = await page.evaluate(extract_js)

            for match in visible_matches:
                key = (match["home_team"], match["away_team"])
                if key not in all_matches:
                    try:
                        self._validate_odds(
                            match["home_win_odds"],
                            match["draw_odds"],
                            match["away_win_odds"],
                        )
                        match["kickoff"] = self._parse_kickoff_time(match["kickoff"])
                        all_matches[key] = match
                    except (ScrapingParseException, ValueError) as e:
                        logger.debug(f"Skipping invalid match: {e}")
                        continue

        return list(all_matches.values())

    def _parse_kickoff_time(self, time_text: str) -> str:
        """Parse kickoff time text to ISO format"""
        if not time_text:
            return ""

        # Handle "astăzi, 20:00" or "mâine, 15:00" format
        time_text = time_text.lower().strip()
        time_match = re.search(r"(\d{1,2}):(\d{2})", time_text)

        if not time_match:
            return time_text

        hour = int(time_match.group(1))
        minute = int(time_match.group(2))

        today = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)

        if "mâine" in time_text or "maine" in time_text:
            today += timedelta(days=1)

        return today.isoformat()

    def _validate_odds(self, home: float, draw: float, away: float) -> None:
        """Validate odds are reasonable"""
        if home <= 1.0 or draw <= 1.0 or away <= 1.0:
            raise ScrapingParseException(f"Invalid odds: home={home}, draw={draw}, away={away}")
        if home > 100.0 or draw > 100.0 or away > 100.0:
            raise ScrapingParseException(f"Odds too high: home={home}, draw={draw}, away={away}")
