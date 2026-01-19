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
    """Scrapes 1X2 odds from Superbet.ro - all football matches"""

    # Updated URL for current site structure
    SUPERBET_URL = "https://superbet.ro/pariuri-sportive/fotbal/astazi"
    LIGA1_URL = "https://superbet.ro/pariuri-sportive/fotbal/romania/superliga/toate"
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

            # Scroll to load more matches (lazy loading)
            await self._scroll_to_load_all(page)

            # Wait for event rows to appear
            try:
                await page.wait_for_selector(
                    self.SELECTORS["event_row"], timeout=15000, state="visible"
                )
            except Exception:
                logger.warning("No event rows found on page")
                return []

            # Extract matches using JavaScript for reliability
            matches = await self._extract_matches_js(page)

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

    async def _scroll_to_load_all(self, page: Page) -> None:
        """Scroll page to trigger lazy loading of all matches"""
        # Wait for initial content to render
        await asyncio.sleep(2)

        # Scroll down multiple times to load lazy content
        for _ in range(15):  # Scroll 15 times to load more content
            await page.evaluate("window.scrollBy(0, 600)")
            await asyncio.sleep(0.4)

        # Scroll back to top
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(1)

    async def _extract_matches_js(self, page: Page) -> list[dict[str, Any]]:
        """Extract match data using JavaScript for better reliability"""
        matches_data = await page.evaluate("""
            () => {
                const matches = [];
                const eventRows = document.querySelectorAll('.e2e-event-row');

                // Build a map of league headers to their positions
                const leagueHeaders = document.querySelectorAll('.e2e-event-group-header');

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

                        // Extract odds - each button has spans, second span is the value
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

                        // Find league by looking at parent structure
                        let league = 'Unknown';
                        let parent = row.parentElement;
                        while (parent && !league.includes(' - ')) {
                            const header = parent.querySelector('.sds-section-title__left h2');
                            if (header && header.textContent.includes(' - ')) {
                                league = header.textContent.trim();
                                break;
                            }
                            // Check for group header wrapper
                            if (parent.classList.contains('e2e-event-group-header')) {
                                const h2 = parent.querySelector('h2');
                                if (h2) {
                                    league = h2.textContent.trim();
                                    break;
                                }
                            }
                            parent = parent.parentElement;
                        }

                        // Alternative: look for preceding h2
                        if (league === 'Unknown') {
                            const allH2s = document.querySelectorAll('h2');
                            const rowRect = row.getBoundingClientRect();
                            for (let i = allH2s.length - 1; i >= 0; i--) {
                                const h2Rect = allH2s[i].getBoundingClientRect();
                                if (h2Rect.top < rowRect.top &&
                                    allH2s[i].textContent.includes(' - ')) {
                                    league = allH2s[i].textContent.trim();
                                    break;
                                }
                            }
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
        """)

        # Post-process: parse kickoff times and validate
        valid_matches = []
        for match in matches_data:
            try:
                self._validate_odds(
                    match["home_win_odds"], match["draw_odds"], match["away_win_odds"]
                )
                match["kickoff"] = self._parse_kickoff_time(match["kickoff"])
                valid_matches.append(match)
            except (ScrapingParseException, ValueError) as e:
                logger.debug(f"Skipping invalid match: {e}")
                continue

        # Remove duplicates (same teams can appear in "Top events" and regular list)
        seen = set()
        unique_matches = []
        for match in valid_matches:
            key = (match["home_team"], match["away_team"])
            if key not in seen:
                seen.add(key)
                unique_matches.append(match)

        return unique_matches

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
