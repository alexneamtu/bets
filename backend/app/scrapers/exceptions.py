"""Custom exceptions for web scraping"""


class ScrapingException(Exception):  # noqa: N818
    """Base exception for scraping errors"""

    pass


class ScrapingBlockedException(ScrapingException):
    """Raised when anti-bot detection triggers (captcha, block)"""

    pass


class ScrapingTimeoutException(ScrapingException):
    """Raised when scrape exceeds configured timeout"""

    pass


class ScrapingParseException(ScrapingException):
    """Raised when HTML structure changed (selectors not found)"""

    pass
