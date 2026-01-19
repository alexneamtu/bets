"""Tests for SuperbetScraper"""

import pytest

from app.scrapers.exceptions import ScrapingParseException
from app.scrapers.superbet_scraper import SuperbetScraper


def test_scraper_initialization():
    """SuperbetScraper should initialize with config"""
    scraper = SuperbetScraper()
    assert scraper.SUPERBET_URL is not None
    assert scraper.TIMEOUT_MS > 0


def test_scraper_has_correct_url():
    """SuperbetScraper should use the current Superbet URL"""
    scraper = SuperbetScraper()
    assert "superbet.ro" in scraper.SUPERBET_URL
    assert "pariuri-sportive" in scraper.SUPERBET_URL
    assert "fotbal" in scraper.SUPERBET_URL


def test_scraper_has_selectors():
    """SuperbetScraper should have CSS selectors defined"""
    scraper = SuperbetScraper()
    assert "event_row" in scraper.SELECTORS
    assert "team1" in scraper.SELECTORS
    assert "team2" in scraper.SELECTORS
    assert "odds_button" in scraper.SELECTORS


def test_validate_odds_accepts_valid():
    """Validator should accept valid odds"""
    scraper = SuperbetScraper()
    scraper._validate_odds(1.50, 3.20, 4.50)
    scraper._validate_odds(2.00, 3.00, 2.50)


def test_validate_odds_rejects_low():
    """Validator should reject odds <= 1.0"""
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Invalid odds"):
        scraper._validate_odds(0.50, 3.20, 4.50)
    with pytest.raises(ScrapingParseException, match="Invalid odds"):
        scraper._validate_odds(1.50, 1.0, 4.50)


def test_validate_odds_rejects_high():
    """Validator should reject odds > 100"""
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Odds too high"):
        scraper._validate_odds(150.0, 3.20, 4.50)


def test_validate_odds_boundary_values():
    """Validator should handle boundary values correctly"""
    scraper = SuperbetScraper()
    # Just above minimum
    scraper._validate_odds(1.01, 1.01, 1.01)
    # At maximum
    scraper._validate_odds(100.0, 100.0, 100.0)


def test_validate_odds_rejects_exactly_one():
    """Validator should reject odds exactly equal to 1.0"""
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Invalid odds"):
        scraper._validate_odds(1.0, 3.20, 4.50)


def test_validate_odds_rejects_slightly_above_max():
    """Validator should reject odds just above 100"""
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Odds too high"):
        scraper._validate_odds(100.01, 3.20, 4.50)


def test_parse_kickoff_time_today():
    """Parser should handle 'astăzi' (today) format"""
    scraper = SuperbetScraper()
    result = scraper._parse_kickoff_time("astăzi, 20:00")
    assert "20:00:00" in result
    # Should be ISO format
    assert "T" in result


def test_parse_kickoff_time_tomorrow():
    """Parser should handle 'mâine' (tomorrow) format"""
    scraper = SuperbetScraper()
    result = scraper._parse_kickoff_time("mâine, 15:30")
    assert "15:30:00" in result
    assert "T" in result


def test_parse_kickoff_time_empty():
    """Parser should handle empty time"""
    scraper = SuperbetScraper()
    result = scraper._parse_kickoff_time("")
    assert result == ""


def test_parse_kickoff_time_no_match():
    """Parser should return original text if no time pattern found"""
    scraper = SuperbetScraper()
    result = scraper._parse_kickoff_time("invalid")
    assert result == "invalid"


def test_parse_kickoff_time_various_formats():
    """Parser should handle various time formats"""
    scraper = SuperbetScraper()

    # Standard format
    result = scraper._parse_kickoff_time("astăzi, 9:00")
    assert "09:00:00" in result or "9:00:00" in result

    # With extra text
    result = scraper._parse_kickoff_time("Astăzi, 22:30 - Live")
    assert "22:30:00" in result
