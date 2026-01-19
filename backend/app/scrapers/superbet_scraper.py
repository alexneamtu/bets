"""Superbet.ro odds scraper using Playwright"""

import asyncio
import logging
from functools import wraps
from typing import Any, Callable, TypeVar, cast

from bs4 import BeautifulSoup
from playwright.async_api import Browser, Page, Playwright, async_playwright

from app.config import settings
from app.scrapers.browser_config import (
    configure_page_stealth,
    create_stealth_context,
    get_browser_launch_options,
)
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

    # Main football page with all leagues
    SUPERBET_URL = "https://www.superbet.ro/sport/fotbal"
    LIGA1_URL = "https://www.superbet.ro/sport/fotbal/romania/liga-1"
    TIMEOUT_MS = settings.scraping_timeout * 1000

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

    async def _scrape_with_browser(
        self, browser: Browser, url: str
    ) -> list[dict[str, Any]]:
        """Scrape matches using browser instance"""
        context = await create_stealth_context(browser)
        page = await context.new_page()
        await configure_page_stealth(page)
        try:
            matches = await self._navigate_and_scrape(page, url)
            return matches
        finally:
            await page.close()
            await context.close()

    @retry_on_timeout(max_retries=settings.scraping_max_retries)
    async def _navigate_and_scrape(
        self, page: Page, url: str
    ) -> list[dict[str, Any]]:
        """Navigate to Superbet and scrape matches"""
        try:
            response = await page.goto(
                url, wait_until="networkidle", timeout=self.TIMEOUT_MS
            )

            if response is None or response.status != 200:
                raise ScrapingBlockedException(
                    f"Failed to load page: status={response.status if response else 'None'}"
                )

            content = await page.content()
            if "captcha" in content.lower() or "blocked" in content.lower():
                raise ScrapingBlockedException("Captcha or block page detected")

            # Scroll to load more matches (lazy loading)
            await self._scroll_to_load_all(page)

            try:
                await page.wait_for_selector(".match-row", timeout=10000, state="visible")
            except Exception:
                logger.warning("No match rows found on page")
                return []

            match_rows = await page.query_selector_all(".match-row")
            if not match_rows:
                return []

            matches = []

            for row in match_rows:
                try:
                    row_html = await row.inner_html()
                    match_data = self._parse_match_row(
                        f"<div class='match-row'>{row_html}</div>"
                    )
                    # Try to get league from context
                    match_data["league"] = await self._get_league_for_row(row, page)
                    matches.append(match_data)
                except ScrapingParseException as e:
                    logger.warning(f"Skipping invalid match row: {e}")
                    continue

            logger.info(f"Successfully scraped {len(matches)} matches")
            return matches

        except TimeoutError as e:
            raise ScrapingTimeoutException(f"Navigation timed out: {e}")
        except Exception as e:
            if isinstance(
                e,
                (ScrapingBlockedException, ScrapingParseException, ScrapingTimeoutException),
            ):
                raise
            logger.error(f"Unexpected scraping error: {e}")
            raise ScrapingParseException(f"Scraping failed: {e}")

    async def _scroll_to_load_all(self, page: Page) -> None:
        """Scroll page to trigger lazy loading of all matches"""
        for _ in range(5):  # Scroll 5 times
            await page.evaluate("window.scrollBy(0, 1000)")
            await asyncio.sleep(0.5)
        # Scroll back to top
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(0.5)

    async def _get_league_for_row(self, row: Any, page: Page) -> str:
        """Try to extract league name for a match row"""
        try:
            # Look for league header above the match row
            league_elem = await row.evaluate(
                """(el) => {
                    let prev = el.previousElementSibling;
                    while (prev) {
                        if (prev.classList.contains('league-header') ||
                            prev.classList.contains('competition-name')) {
                            return prev.textContent;
                        }
                        prev = prev.previousElementSibling;
                    }
                    return null;
                }"""
            )
            if league_elem:
                return str(league_elem).strip()
        except Exception:
            pass
        return "Unknown"

    def _parse_match_row(self, row_html: str) -> dict[str, Any]:
        """Parse a single match row from HTML"""
        try:
            soup = BeautifulSoup(row_html, "html.parser")

            home_elem = soup.find("div", class_="team-home")
            away_elem = soup.find("div", class_="team-away")
            if not home_elem or not away_elem:
                raise ScrapingParseException("Team elements not found")

            home_team = home_elem.get_text(strip=True)
            away_team = away_elem.get_text(strip=True)

            odds_container = soup.find("div", class_="odds")
            if not odds_container:
                raise ScrapingParseException("Odds container not found")

            home_odd_elem = odds_container.find("span", class_="odd-home")
            draw_odd_elem = odds_container.find("span", class_="odd-draw")
            away_odd_elem = odds_container.find("span", class_="odd-away")

            if not all([home_odd_elem, draw_odd_elem, away_odd_elem]):
                raise ScrapingParseException("Odds elements not found")

            assert home_odd_elem is not None
            assert draw_odd_elem is not None
            assert away_odd_elem is not None
            home_odds = float(home_odd_elem.get_text(strip=True))
            draw_odds = float(draw_odd_elem.get_text(strip=True))
            away_odds = float(away_odd_elem.get_text(strip=True))

            self._validate_odds(home_odds, draw_odds, away_odds)

            kickoff_elem = soup.find("div", class_="kickoff")
            kickoff = kickoff_elem.get_text(strip=True) if kickoff_elem else None

            return {
                "home_team": home_team,
                "away_team": away_team,
                "home_win_odds": home_odds,
                "draw_odds": draw_odds,
                "away_win_odds": away_odds,
                "kickoff": kickoff,
                "league": "Unknown",  # Will be set by caller
            }

        except (ValueError, AttributeError) as e:
            raise ScrapingParseException(f"Failed to parse match row: {e}")

    def _validate_odds(self, home: float, draw: float, away: float) -> None:
        """Validate odds are reasonable"""
        if home <= 1.0 or draw <= 1.0 or away <= 1.0:
            raise ScrapingParseException(f"Invalid odds: home={home}, draw={draw}, away={away}")
        if home > 100.0 or draw > 100.0 or away > 100.0:
            raise ScrapingParseException(f"Odds too high: home={home}, draw={draw}, away={away}")
