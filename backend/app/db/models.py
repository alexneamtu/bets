from datetime import date as date_type
from datetime import datetime, timezone
from typing import Optional

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return current UTC time as naive datetime (for PostgreSQL TIMESTAMP WITHOUT TIME ZONE)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(AsyncAttrs, DeclarativeBase):
    pass


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    country: Mapped[str] = mapped_column(String(50))
    avg_goals_per_match: Mapped[float] = mapped_column(Numeric(3, 2), default=2.7)
    home_advantage: Mapped[float] = mapped_column(Numeric(3, 2), default=1.3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    competitors: Mapped[list["Competitor"]] = relationship(back_populates="league")


class Competitor(Base):
    """
    Generic competitor entity - can be a football team or tennis player.
    Used for tracking ratings and match history across sports.
    """

    __tablename__ = "competitors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    sport: Mapped[str] = mapped_column(String(20), default="football")  # football, tennis
    league_id: Mapped[Optional[int]] = mapped_column(ForeignKey("leagues.id"), nullable=True)
    attack_rating: Mapped[float] = mapped_column(Numeric(4, 3), default=1.0)
    defense_rating: Mapped[float] = mapped_column(Numeric(4, 3), default=1.0)
    matches_analyzed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    league: Mapped[Optional["League"]] = relationship(back_populates="competitors")
    rating_snapshots: Mapped[list["RatingSnapshot"]] = relationship(back_populates="competitor")

    __table_args__ = (
        UniqueConstraint("name", "sport"),
        Index("idx_competitors_sport", "sport"),
        CheckConstraint("sport IN ('football', 'tennis')", name="chk_sport"),
    )


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[str] = mapped_column(String(20), default="football")
    league_id: Mapped[Optional[int]] = mapped_column(ForeignKey("leagues.id"), nullable=True)
    home_competitor_id: Mapped[int] = mapped_column(ForeignKey("competitors.id"))
    away_competitor_id: Mapped[int] = mapped_column(ForeignKey("competitors.id"))
    kickoff: Mapped[datetime] = mapped_column(DateTime)
    home_score: Mapped[Optional[int]]
    away_score: Mapped[Optional[int]]
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    home_competitor: Mapped["Competitor"] = relationship(foreign_keys=[home_competitor_id])
    away_competitor: Mapped["Competitor"] = relationship(foreign_keys=[away_competitor_id])

    __table_args__ = (
        CheckConstraint("home_competitor_id != away_competitor_id", name="different_competitors"),
        Index("idx_matches_kickoff", "kickoff"),
        Index("idx_matches_status", "status"),
        Index("idx_matches_sport", "sport"),
    )


class ScrapedOdds(Base):
    __tablename__ = "scraped_odds"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[Optional[int]] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    bookmaker: Mapped[str] = mapped_column(String(50), server_default="superbet")
    home_win_odds: Mapped[float] = mapped_column(Numeric(5, 2))
    draw_odds: Mapped[float] = mapped_column(Numeric(5, 2))
    away_win_odds: Mapped[float] = mapped_column(Numeric(5, 2))
    # Uses server_default for consistent timezone handling and audit trail
    scraped_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    is_latest: Mapped[bool] = mapped_column(Boolean, server_default=sa.text("true"))

    match: Mapped[Optional["Match"]] = relationship()

    __table_args__ = (
        CheckConstraint("home_win_odds > 1.0", name="chk_home_odds"),
        CheckConstraint("draw_odds > 1.0", name="chk_draw_odds"),
        CheckConstraint("away_win_odds > 1.0", name="chk_away_odds"),
        Index("idx_scraped_odds_match", "match_id", "scraped_at", postgresql_using="btree"),
        Index(
            "idx_scraped_odds_latest", "match_id", "is_latest", postgresql_where="is_latest = true"
        ),
        Index("idx_scraped_odds_bookmaker", "bookmaker"),
    )


class ScrapeJob(Base):
    __tablename__ = "scrape_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20))  # pending, success, failed
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    matches_found: Mapped[int] = mapped_column(Integer, server_default="0")
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    user_agent: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("status IN ('pending', 'success', 'failed')", name="chk_status"),
        Index("idx_scrape_jobs_status", "status"),
        Index("idx_scrape_jobs_started_at", "started_at"),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(DateTime)  # The day this recommendation is for
    home_team: Mapped[str] = mapped_column(String(100))
    away_team: Mapped[str] = mapped_column(String(100))
    league: Mapped[str] = mapped_column(String(100))
    kickoff: Mapped[datetime] = mapped_column(DateTime)
    best_bet: Mapped[str] = mapped_column(String(20))  # "Home", "Draw", "Away"
    odds: Mapped[float] = mapped_column(Numeric(5, 2))
    edge_percent: Mapped[float] = mapped_column(Numeric(5, 2))
    model_probability: Mapped[float] = mapped_column(Numeric(5, 4))
    implied_probability: Mapped[float] = mapped_column(Numeric(5, 4))
    stake_ron: Mapped[float] = mapped_column(Numeric(6, 2))
    news_summary: Mapped[Optional[str]] = mapped_column(Text)
    key_factors: Mapped[Optional[str]] = mapped_column(Text)  # JSON array as string

    # Results (filled after match)
    home_score: Mapped[Optional[int]] = mapped_column(Integer)
    away_score: Mapped[Optional[int]] = mapped_column(Integer)
    outcome: Mapped[Optional[str]] = mapped_column(String(20))  # "won", "lost", "void"
    profit_ron: Mapped[Optional[float]] = mapped_column(Numeric(8, 2))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    result_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    __table_args__ = (
        Index("idx_recommendations_date", "date"),
        Index("idx_recommendations_outcome", "outcome"),
    )


class DailyPick(Base):
    """Daily ticket picks - one Best Bet and one Alternative per day."""

    __tablename__ = "daily_picks"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date_type] = mapped_column(Date, unique=True, index=True)

    # Best Bet ticket
    best_bet_selections: Mapped[str] = mapped_column(Text)  # JSON string
    best_bet_odds: Mapped[float] = mapped_column(Float)
    best_bet_stake: Mapped[float] = mapped_column(Float, default=10.0)
    best_bet_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    best_bet_result: Mapped[str] = mapped_column(String(20), default="pending")
    best_bet_pnl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    best_bet_placed: Mapped[bool] = mapped_column(Boolean, default=False)

    # Alternative ticket
    alt_selections: Mapped[str] = mapped_column(Text)  # JSON string
    alt_odds: Mapped[float] = mapped_column(Float)
    alt_stake: Mapped[float] = mapped_column(Float, default=10.0)
    alt_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    alt_result: Mapped[str] = mapped_column(String(20), default="pending")
    alt_pnl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    alt_placed: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint(
            "best_bet_result IN ('pending', 'won', 'lost', 'partial')", name="chk_best_bet_result"
        ),
        CheckConstraint(
            "alt_result IN ('pending', 'won', 'lost', 'partial')", name="chk_alt_result"
        ),
    )


class RatingSnapshot(Base):
    """
    Historical snapshots of competitor ratings.
    Tracks how ratings evolve over time as more matches are analyzed.
    """

    __tablename__ = "rating_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    competitor_id: Mapped[int] = mapped_column(ForeignKey("competitors.id", ondelete="CASCADE"))
    attack_rating: Mapped[float] = mapped_column(Numeric(4, 3))
    defense_rating: Mapped[float] = mapped_column(Numeric(4, 3))
    matches_analyzed: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    competitor: Mapped["Competitor"] = relationship(back_populates="rating_snapshots")

    __table_args__ = (Index("idx_rating_snapshots_competitor", "competitor_id", "recorded_at"),)


class ScrapedMatchCache(Base):
    """
    Cached scraped match data for persistence across deployments.
    Stores raw match data from scrapers (football and tennis).
    """

    __tablename__ = "scraped_match_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[str] = mapped_column(String(20))  # football, tennis
    home_team: Mapped[str] = mapped_column(String(150))
    away_team: Mapped[str] = mapped_column(String(150))
    league: Mapped[str] = mapped_column(String(150))
    kickoff: Mapped[datetime] = mapped_column(DateTime)
    home_odds: Mapped[float] = mapped_column(Numeric(6, 2))
    draw_odds: Mapped[Optional[float]] = mapped_column(Numeric(6, 2), nullable=True)
    away_odds: Mapped[float] = mapped_column(Numeric(6, 2))
    scraped_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    match_data: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )  # Full JSON for extra fields

    __table_args__ = (
        UniqueConstraint("sport", "home_team", "away_team", "kickoff", name="uq_match_cache"),
        Index("idx_match_cache_sport", "sport"),
        Index("idx_match_cache_kickoff", "kickoff"),
        Index("idx_match_cache_scraped", "scraped_at"),
    )


class ResearchCache(Base):
    """
    Cached research data for matches to reduce API calls.
    Stores tipster predictions and news summaries.
    """

    __tablename__ = "research_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    home_team: Mapped[str] = mapped_column(String(150))
    away_team: Mapped[str] = mapped_column(String(150))
    sport: Mapped[str] = mapped_column(String(20), default="football")
    research_data: Mapped[str] = mapped_column(Text)  # JSON serialized MatchResearch
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    __table_args__ = (
        UniqueConstraint("home_team", "away_team", "sport", name="uq_research_cache"),
        Index("idx_research_cache_teams", "home_team", "away_team"),
        Index("idx_research_cache_fetched", "fetched_at"),
    )


# Alias for backwards compatibility
Team = Competitor
