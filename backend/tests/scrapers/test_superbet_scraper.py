"""Tests for SuperbetScraper"""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from app.scrapers.exceptions import ScrapingParseException
from app.scrapers.superbet_scraper import SuperbetScraper


def test_scraper_initialization():
    """SuperbetScraper should initialize with config"""
    scraper = SuperbetScraper()
    assert scraper.SUPERBET_URL is not None
    assert scraper.TIMEOUT_MS > 0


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


def test_parse_match_row_extracts_data():
    """Parser should extract match data from HTML"""
    html = """
    <div class="match-row" data-match-id="1">
        <div class="team-home">FCSB</div>
        <div class="team-away">CFR Cluj</div>
        <div class="kickoff">2026-01-20 18:00</div>
        <div class="odds">
            <span class="odd-home">1.85</span>
            <span class="odd-draw">3.40</span>
            <span class="odd-away">4.20</span>
        </div>
    </div>
    """
    scraper = SuperbetScraper()
    match = scraper._parse_match_row(html)
    assert match["home_team"] == "FCSB"
    assert match["away_team"] == "CFR Cluj"
    assert match["home_win_odds"] == 1.85
    assert match["draw_odds"] == 3.40
    assert match["away_win_odds"] == 4.20


def test_parse_match_row_handles_whitespace():
    """Parser should handle extra whitespace"""
    html = """
    <div class="match-row">
        <div class="team-home">  FCSB  </div>
        <div class="team-away">  CFR Cluj  </div>
        <div class="odds">
            <span class="odd-home">  1.85  </span>
            <span class="odd-draw">3.40</span>
            <span class="odd-away">4.20</span>
        </div>
    </div>
    """
    scraper = SuperbetScraper()
    match = scraper._parse_match_row(html)
    assert match["home_team"] == "FCSB"
    assert match["away_team"] == "CFR Cluj"


def test_parse_match_row_missing_team_elements():
    """Parser should raise exception when team elements are missing"""
    html = """
    <div class="match-row">
        <div class="odds">
            <span class="odd-home">1.85</span>
            <span class="odd-draw">3.40</span>
            <span class="odd-away">4.20</span>
        </div>
    </div>
    """
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Team elements not found"):
        scraper._parse_match_row(html)


def test_parse_match_row_missing_odds_container():
    """Parser should raise exception when odds container is missing"""
    html = """
    <div class="match-row">
        <div class="team-home">FCSB</div>
        <div class="team-away">CFR Cluj</div>
    </div>
    """
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Odds container not found"):
        scraper._parse_match_row(html)


def test_parse_match_row_missing_odds_elements():
    """Parser should raise exception when odds elements are missing"""
    html = """
    <div class="match-row">
        <div class="team-home">FCSB</div>
        <div class="team-away">CFR Cluj</div>
        <div class="odds">
            <span class="odd-home">1.85</span>
        </div>
    </div>
    """
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Odds elements not found"):
        scraper._parse_match_row(html)


def test_parse_match_row_invalid_odds_value():
    """Parser should raise exception when odds value is not a number"""
    html = """
    <div class="match-row">
        <div class="team-home">FCSB</div>
        <div class="team-away">CFR Cluj</div>
        <div class="odds">
            <span class="odd-home">invalid</span>
            <span class="odd-draw">3.40</span>
            <span class="odd-away">4.20</span>
        </div>
    </div>
    """
    scraper = SuperbetScraper()
    with pytest.raises(ScrapingParseException, match="Failed to parse match row"):
        scraper._parse_match_row(html)


def test_parse_sample_html_file():
    """Parser should work with sample HTML fixture"""
    fixture_path = Path(__file__).parent.parent / "fixtures" / "superbet_sample.html"
    html = fixture_path.read_text()

    scraper = SuperbetScraper()
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.find_all("div", class_="match-row")

    matches = [scraper._parse_match_row(str(row)) for row in rows]

    assert len(matches) == 2
    assert matches[0]["home_team"] == "FCSB"
    assert matches[0]["away_team"] == "CFR Cluj"
    assert matches[0]["home_win_odds"] == 1.85
    assert matches[0]["draw_odds"] == 3.40
    assert matches[0]["away_win_odds"] == 4.20
    assert matches[0]["kickoff"] == "2026-01-20 18:00"
    assert matches[1]["home_team"] == "Universitatea Craiova"
    assert matches[1]["away_team"] == "Rapid București"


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
