"""Tests for ScrapingService orchestration logic"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.db.models import Competitor, League, Match, ScrapedOdds, ScrapeJob
from app.repositories.odds_repository import OddsRepository
from app.services.scraping_service import ScrapingService


async def create_test_match(session, match_id: int = 1) -> Match:
    """Helper to create test match with required dependencies"""
    # Let database auto-generate IDs
    league = League(name="Liga 1", country="Romania")
    session.add(league)
    await session.flush()  # Generate ID

    competitor1 = Competitor(name="FCSB", league_id=league.id)
    competitor2 = Competitor(name="CFR Cluj", league_id=league.id)
    session.add_all([competitor1, competitor2])
    await session.flush()  # Generate IDs

    # Create match with explicit ID for test tracking
    match = Match(
        id=match_id,
        league_id=league.id,
        home_competitor_id=competitor1.id,
        away_competitor_id=competitor2.id,
        kickoff=datetime.now(timezone.utc) + timedelta(days=1),
        status="scheduled",
    )
    session.add(match)
    await session.commit()
    return match


async def create_cached_odds(
    session,
    match_id: int,
    scraped_at: datetime,
    home_odds: float = 2.50,
    draw_odds: float = 3.20,
    away_odds: float = 2.80,
) -> ScrapedOdds:
    """Helper to create cached odds with specific timestamp"""
    odds = ScrapedOdds(
        match_id=match_id,
        bookmaker="superbet",
        home_win_odds=home_odds,
        draw_odds=draw_odds,
        away_win_odds=away_odds,
        scraped_at=scraped_at,
        is_latest=True,
    )
    session.add(odds)
    await session.commit()
    return odds


async def create_scrape_jobs(session, count: int, started_at: datetime) -> list[ScrapeJob]:
    """Helper to create multiple scrape jobs at a given time"""
    jobs = []
    for i in range(count):
        job = ScrapeJob(
            status="success",
            started_at=started_at + timedelta(minutes=i),
            completed_at=started_at + timedelta(minutes=i, seconds=30),
            matches_found=5,
        )
        session.add(job)
        jobs.append(job)
    await session.commit()
    return jobs


@pytest.mark.asyncio
async def test_get_matches_scrapes_when_no_cache(test_db):
    """Should scrape when no cached data exists"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.return_value = [
        {
            "home_team": "FCSB",
            "away_team": "CFR Cluj",
            "home_win_odds": 2.50,
            "draw_odds": 3.20,
            "away_win_odds": 2.80,
            "kickoff": "2024-01-20 20:00",
        }
    ]

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    mock_scraper.scrape_liga1_matches.assert_called_once()
    assert response.metadata.data_source == "scraped"
    assert response.metadata.freshness == "fresh"
    assert len(response.matches) == 1


@pytest.mark.asyncio
async def test_get_matches_uses_fresh_cache(test_db):
    """Should use cache if data is fresh (< 15 min)"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create fresh cached data (5 minutes old)
    fresh_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    await create_cached_odds(test_db, match_id=1, scraped_at=fresh_time)

    mock_scraper = AsyncMock()
    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    mock_scraper.scrape_liga1_matches.assert_not_called()
    assert response.metadata.data_source == "cached"
    assert response.metadata.freshness == "fresh"
    assert response.metadata.minutes_old <= 6  # Allow some tolerance


@pytest.mark.asyncio
async def test_get_matches_handles_stale_cache(test_db):
    """Should return stale cache but indicate staleness"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create stale cached data (20 minutes old, beyond 15 min TTL)
    stale_time = datetime.now(timezone.utc) - timedelta(minutes=20)
    await create_cached_odds(test_db, match_id=1, scraped_at=stale_time)

    mock_scraper = AsyncMock()
    # Scraper fails, forcing fallback to stale cache
    mock_scraper.scrape_liga1_matches.side_effect = Exception("Scraping failed")

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    assert response.metadata.data_source == "cached"
    assert response.metadata.freshness == "stale"
    assert response.metadata.minutes_old >= 20


@pytest.mark.asyncio
async def test_scrape_failure_falls_back_to_cache(test_db):
    """Should fall back to cached data if scrape fails"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create cached data (expired but still usable as fallback)
    expired_time = datetime.now(timezone.utc) - timedelta(minutes=30)
    await create_cached_odds(
        test_db,
        match_id=1,
        scraped_at=expired_time,
        home_odds=1.85,
        draw_odds=3.50,
        away_odds=4.20,
    )

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.side_effect = Exception("Network error")

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    assert len(response.matches) == 1
    assert response.metadata.data_source == "cached"
    # Verify we got the cached odds values
    assert float(response.matches[0]["home_win_odds"]) == 1.85


@pytest.mark.asyncio
async def test_rate_limiting_forces_cache(test_db):
    """Should force cached data if rate limit exceeded"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create many recent scrape jobs to exceed rate limit (default: 20 per hour)
    recent_time = datetime.now(timezone.utc) - timedelta(minutes=30)
    await create_scrape_jobs(test_db, count=25, started_at=recent_time)

    # Create cached data
    cached_time = datetime.now(timezone.utc) - timedelta(minutes=10)
    await create_cached_odds(test_db, match_id=1, scraped_at=cached_time)

    mock_scraper = AsyncMock()
    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    mock_scraper.scrape_liga1_matches.assert_not_called()
    assert response.metadata.data_source == "cached"


@pytest.mark.asyncio
async def test_get_matches_returns_empty_when_no_data(test_db):
    """Should return empty list when no cache and scraper returns nothing"""
    # Arrange
    repository = OddsRepository(test_db)

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.return_value = []

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    assert len(response.matches) == 0
    assert response.metadata.data_source == "scraped"


@pytest.mark.asyncio
async def test_get_matches_creates_scrape_job(test_db):
    """Should create scrape job record when scraping"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.return_value = [
        {
            "home_team": "FCSB",
            "away_team": "CFR Cluj",
            "home_win_odds": 2.50,
            "draw_odds": 3.20,
            "away_win_odds": 2.80,
            "kickoff": "2024-01-20 20:00",
        }
    ]

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    await service.get_matches()

    # Assert
    result = await test_db.execute(select(ScrapeJob))
    jobs = result.scalars().all()
    assert len(jobs) == 1
    assert jobs[0].status == "success"
    assert jobs[0].matches_found == 1


@pytest.mark.asyncio
async def test_get_matches_records_failed_scrape_job(test_db):
    """Should record failed scrape job when scraping fails"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create some cached data so we have something to return
    cached_time = datetime.now(timezone.utc) - timedelta(minutes=20)
    await create_cached_odds(test_db, match_id=1, scraped_at=cached_time)

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.side_effect = Exception("Scraping failed")

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    await service.get_matches()

    # Assert
    result = await test_db.execute(select(ScrapeJob))
    jobs = result.scalars().all()
    assert len(jobs) == 1
    assert jobs[0].status == "failed"
    assert "Scraping failed" in jobs[0].error_message


@pytest.mark.asyncio
async def test_metadata_includes_cache_age(test_db):
    """Should include cache age in metadata"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create 12-minute old cached data
    cached_time = datetime.now(timezone.utc) - timedelta(minutes=12)
    await create_cached_odds(test_db, match_id=1, scraped_at=cached_time)

    mock_scraper = AsyncMock()
    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches()

    # Assert
    assert response.metadata.minutes_old >= 11
    assert response.metadata.minutes_old <= 13


@pytest.mark.asyncio
async def test_force_refresh_ignores_cache(test_db):
    """Should ignore cache and scrape when force_refresh is True"""
    # Arrange
    await create_test_match(test_db)
    repository = OddsRepository(test_db)

    # Create very fresh cached data
    fresh_time = datetime.now(timezone.utc) - timedelta(minutes=1)
    await create_cached_odds(test_db, match_id=1, scraped_at=fresh_time)

    mock_scraper = AsyncMock()
    mock_scraper.scrape_liga1_matches.return_value = [
        {
            "home_team": "FCSB",
            "away_team": "CFR Cluj",
            "home_win_odds": 3.00,
            "draw_odds": 3.50,
            "away_win_odds": 2.20,
            "kickoff": "2024-01-20 20:00",
        }
    ]

    service = ScrapingService(repository=repository, scraper=mock_scraper)

    # Act
    response = await service.get_matches(force_refresh=True)

    # Assert
    mock_scraper.scrape_liga1_matches.assert_called_once()
    assert response.metadata.data_source == "scraped"
    assert response.metadata.freshness == "fresh"
