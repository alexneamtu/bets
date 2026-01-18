"""Web scraping module"""

from app.scrapers.exceptions import (
    ScrapingException,
    ScrapingBlockedException,
    ScrapingTimeoutException,
    ScrapingParseException,
)

__all__ = [
    "ScrapingException",
    "ScrapingBlockedException",
    "ScrapingTimeoutException",
    "ScrapingParseException",
]
