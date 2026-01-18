"""Web scraping module"""

from app.scrapers.browser_config import (
    configure_page_stealth,
    create_stealth_context,
    get_browser_launch_options,
)
from app.scrapers.exceptions import (
    ScrapingBlockedException,
    ScrapingException,
    ScrapingParseException,
    ScrapingTimeoutException,
)
from app.scrapers.superbet_scraper import SuperbetScraper

__all__ = [
    "ScrapingBlockedException",
    "ScrapingException",
    "ScrapingParseException",
    "ScrapingTimeoutException",
    "SuperbetScraper",
    "configure_page_stealth",
    "create_stealth_context",
    "get_browser_launch_options",
]
