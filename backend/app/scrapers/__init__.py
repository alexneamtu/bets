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

__all__ = [
    "ScrapingBlockedException",
    "ScrapingException",
    "ScrapingParseException",
    "ScrapingTimeoutException",
    "configure_page_stealth",
    "create_stealth_context",
    "get_browser_launch_options",
]
