"""Tests for OddsRepository"""

from datetime import datetime, timedelta
import pytest
from sqlalchemy import select
from app.repositories.odds_repository import OddsRepository
from app.db.models import ScrapedOdds, ScrapeJob, Match


@pytest.mark.asyncio
async def test_save_odds_creates_records(test_db):
    """Test saving odds creates ScrapedOdds records"""
    repo = OddsRepository(test_db)

    # Create dependencies first (league and teams)
    from app.db.models import League, Team

    league = League(id=1, name="Test League", country="Test Country")
    test_db.add(league)
    await test_db.flush()

    team1 = Team(id=1, name="Team 1", league_id=1)
    team2 = Team(id=2, name="Team 2", league_id=1)
    test_db.add(team1)
    test_db.add(team2)
    await test_db.flush()

    # Create a match
    match = Match(
        id=1,
        league_id=1,
        home_team_id=1,
        away_team_id=2,
        kickoff=datetime.utcnow(),
        status="scheduled"
    )
    test_db.add(match)
    await test_db.commit()

    # Save odds
    odds_data = [
        {
            "match_id": 1,
            "home_win_odds": 2.50,
            "draw_odds": 3.20,
            "away_win_odds": 2.80
        }
    ]

    await repo.save_odds(odds_data, bookmaker="superbet")

    # Verify odds were saved
    result = await test_db.execute(select(ScrapedOdds))
    odds = result.scalars().all()

    assert len(odds) == 1
    assert odds[0].match_id == 1
    assert odds[0].bookmaker == "superbet"
    assert float(odds[0].home_win_odds) == 2.50
    assert float(odds[0].draw_odds) == 3.20
    assert float(odds[0].away_win_odds) == 2.80
    assert odds[0].is_latest is True


@pytest.mark.asyncio
async def test_get_latest_odds_returns_recent(test_db):
    """Test get_latest_odds returns only the most recent odds"""
    repo = OddsRepository(test_db)

    # Create dependencies first (league and teams)
    from app.db.models import League, Team

    league = League(id=1, name="Test League", country="Test Country")
    test_db.add(league)
    await test_db.flush()

    team1 = Team(id=1, name="Team 1", league_id=1)
    team2 = Team(id=2, name="Team 2", league_id=1)
    test_db.add(team1)
    test_db.add(team2)
    await test_db.flush()

    # Create a match
    match = Match(
        id=1,
        league_id=1,
        home_team_id=1,
        away_team_id=2,
        kickoff=datetime.utcnow(),
        status="scheduled"
    )
    test_db.add(match)
    await test_db.commit()

    # Save old odds
    old_odds = ScrapedOdds(
        match_id=1,
        bookmaker="superbet",
        home_win_odds=2.00,
        draw_odds=3.00,
        away_win_odds=2.50,
        is_latest=False
    )
    test_db.add(old_odds)

    # Save new odds (latest)
    new_odds = ScrapedOdds(
        match_id=1,
        bookmaker="superbet",
        home_win_odds=2.50,
        draw_odds=3.20,
        away_win_odds=2.80,
        is_latest=True
    )
    test_db.add(new_odds)
    await test_db.commit()

    # Get latest odds
    latest = await repo.get_latest_odds(match_id=1, bookmaker="superbet")

    assert latest is not None
    assert float(latest.home_win_odds) == 2.50
    assert latest.is_latest is True


@pytest.mark.asyncio
async def test_count_recent_scrapes(test_db):
    """Test counting recent scrapes for rate limiting"""
    repo = OddsRepository(test_db)

    # Create scrape jobs at different times
    now = datetime.utcnow()

    # Recent job (within 1 hour)
    recent_job = ScrapeJob(
        status="success",
        started_at=now - timedelta(minutes=30),
        completed_at=now - timedelta(minutes=29)
    )
    test_db.add(recent_job)

    # Old job (outside 1 hour)
    old_job = ScrapeJob(
        status="success",
        started_at=now - timedelta(hours=2),
        completed_at=now - timedelta(hours=2, minutes=1)
    )
    test_db.add(old_job)
    await test_db.commit()

    # Count recent scrapes
    count = await repo.count_recent_scrapes(hours=1)

    assert count == 1


@pytest.mark.asyncio
async def test_create_scrape_job(test_db):
    """Test creating a scrape job"""
    repo = OddsRepository(test_db)

    job_id = await repo.create_scrape_job(
        status="pending",
        user_agent="Mozilla/5.0"
    )

    assert job_id is not None

    # Verify job was created
    result = await test_db.execute(select(ScrapeJob).where(ScrapeJob.id == job_id))
    job = result.scalar_one()

    assert job.status == "pending"
    assert job.user_agent == "Mozilla/5.0"
    assert job.started_at is not None


@pytest.mark.asyncio
async def test_update_scrape_job(test_db):
    """Test updating a scrape job"""
    repo = OddsRepository(test_db)

    # Create a job
    job_id = await repo.create_scrape_job(
        status="pending",
        user_agent="Mozilla/5.0"
    )

    # Update the job
    await repo.update_scrape_job(
        job_id=job_id,
        status="success",
        matches_found=10,
        error_message=None
    )

    # Verify update
    result = await test_db.execute(select(ScrapeJob).where(ScrapeJob.id == job_id))
    job = result.scalar_one()

    assert job.status == "success"
    assert job.matches_found == 10
    assert job.completed_at is not None


@pytest.mark.asyncio
async def test_get_scrape_job(test_db):
    """Test retrieving a scrape job"""
    repo = OddsRepository(test_db)

    # Create and update a job
    job_id = await repo.create_scrape_job(
        status="pending",
        user_agent="Mozilla/5.0"
    )

    await repo.update_scrape_job(
        job_id=job_id,
        status="success",
        matches_found=5,
        error_message=None
    )

    # Get the job
    job = await repo.get_scrape_job(job_id)

    assert job is not None
    assert job.id == job_id
    assert job.status == "success"
    assert job.matches_found == 5
