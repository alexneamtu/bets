"""Test custom scraping exceptions"""

import pytest

from app.scrapers.exceptions import (
    ScrapingBlockedException,
    ScrapingException,
    ScrapingParseException,
    ScrapingTimeoutException,
)


def test_scraping_exception_is_base():
    """ScrapingException should be base for all scraping errors"""
    assert issubclass(ScrapingBlockedException, ScrapingException)
    assert issubclass(ScrapingTimeoutException, ScrapingException)
    assert issubclass(ScrapingParseException, ScrapingException)


def test_scraping_exceptions_can_be_raised():
    """All exceptions should be raisable with message"""
    with pytest.raises(ScrapingException, match="test error"):
        raise ScrapingException("test error")

    with pytest.raises(ScrapingBlockedException, match="blocked"):
        raise ScrapingBlockedException("blocked")

    with pytest.raises(ScrapingTimeoutException, match="timeout"):
        raise ScrapingTimeoutException("timeout")

    with pytest.raises(ScrapingParseException, match="parse error"):
        raise ScrapingParseException("parse error")


def test_exceptions_can_be_caught_by_base():
    """Specific exceptions should be catchable as base ScrapingException"""
    with pytest.raises(ScrapingException):
        raise ScrapingBlockedException("blocked")

    with pytest.raises(ScrapingException):
        raise ScrapingTimeoutException("timeout")

    with pytest.raises(ScrapingException):
        raise ScrapingParseException("parse")
