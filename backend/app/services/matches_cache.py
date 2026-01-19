"""File and database-backed cache for scraped matches."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

if TYPE_CHECKING:
    from app.repositories.match_cache_repository import MatchCacheRepository

logger = logging.getLogger(__name__)


def _get_repository(session: AsyncSession) -> "MatchCacheRepository":
    """Get repository instance (lazy import to avoid circular deps)."""
    from app.repositories.match_cache_repository import MatchCacheRepository

    return MatchCacheRepository(session)


# Cache file locations
CACHE_DIR = Path(settings.data_dir)
CACHE_FILE = CACHE_DIR / "scraped_matches.json"
TENNIS_CACHE_FILE = CACHE_DIR / "scraped_tennis.json"


def _get_match_key(match: dict[str, Any]) -> tuple[str, str]:
    """Get unique key for a football match (home_team, away_team)."""
    return (match.get("home_team", ""), match.get("away_team", ""))


def save_matches_to_cache(matches: list[dict[str, Any]], merge: bool = True) -> None:
    """
    Save scraped matches to file cache.

    Args:
        matches: New matches to save
        merge: If True, merge with existing data (update duplicates, keep unique old matches).
               If False, replace all existing data.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if merge:
        # Load existing matches
        existing_matches, _ = load_matches_from_cache()
        existing_by_key = {_get_match_key(m): m for m in existing_matches}

        # Update with new matches (new matches override duplicates)
        for match in matches:
            key = _get_match_key(match)
            existing_by_key[key] = match

        merged_matches = list(existing_by_key.values())
        added = len(matches)
        total = len(merged_matches)
        logger.info(f"Merged {added} new matches with existing cache -> {total} total")
    else:
        merged_matches = matches

    cache_data = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "matches_count": len(merged_matches),
        "matches": merged_matches,
    }

    with open(CACHE_FILE, "w") as f:
        json.dump(cache_data, f, indent=2, default=str)

    logger.info(f"Saved {len(merged_matches)} matches to cache at {CACHE_FILE}")


def load_matches_from_cache() -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """
    Load matches from file cache.

    Returns:
        Tuple of (matches list, metadata dict or None if cache miss)
    """
    if not CACHE_FILE.exists():
        logger.debug("No cache file found")
        return [], None

    try:
        with open(CACHE_FILE) as f:
            cache_data: dict[str, Any] = json.load(f)

        matches: list[dict[str, Any]] = cache_data.get("matches", [])
        scraped_at_str = cache_data.get("scraped_at")

        if scraped_at_str:
            scraped_at = datetime.fromisoformat(scraped_at_str.replace("Z", "+00:00"))
            age_minutes = (datetime.now(timezone.utc) - scraped_at).total_seconds() / 60
        else:
            age_minutes = 9999

        # Check cache freshness (default 60 min TTL)
        cache_ttl_minutes = getattr(settings, "scraping_cache_ttl", 3600) // 60
        is_fresh = age_minutes < cache_ttl_minutes

        metadata = {
            "data_source": "cached",
            "scraped_at": scraped_at_str,
            "freshness": "fresh" if is_fresh else "stale",
            "minutes_old": int(age_minutes),
            "matches_count": len(matches),
        }

        logger.info(
            f"Loaded {len(matches)} matches from cache "
            f"(age: {int(age_minutes)} min, fresh: {is_fresh})"
        )
        return matches, metadata

    except (json.JSONDecodeError, KeyError) as e:
        logger.warning(f"Failed to load cache: {e}")
        return [], None


def clear_cache() -> None:
    """Clear the matches cache."""
    if CACHE_FILE.exists():
        CACHE_FILE.unlink()
        logger.info("Cache cleared")


# Tennis cache functions
def _get_tennis_match_key(match: dict[str, Any]) -> tuple[str, str]:
    """Get unique key for a tennis match (player1, player2)."""
    return (match.get("player1", ""), match.get("player2", ""))


def save_tennis_to_cache(matches: list[dict[str, Any]], merge: bool = True) -> None:
    """
    Save scraped tennis matches to file cache.

    Args:
        matches: New matches to save
        merge: If True, merge with existing data (update duplicates, keep unique old matches).
               If False, replace all existing data.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if merge:
        # Load existing matches
        existing_matches, _ = load_tennis_from_cache()
        existing_by_key = {_get_tennis_match_key(m): m for m in existing_matches}

        # Update with new matches (new matches override duplicates)
        for match in matches:
            key = _get_tennis_match_key(match)
            existing_by_key[key] = match

        merged_matches = list(existing_by_key.values())
        added = len(matches)
        total = len(merged_matches)
        logger.info(f"Merged {added} new tennis matches with existing cache -> {total} total")
    else:
        merged_matches = matches

    cache_data = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "matches_count": len(merged_matches),
        "matches": merged_matches,
    }

    with open(TENNIS_CACHE_FILE, "w") as f:
        json.dump(cache_data, f, indent=2, default=str)

    logger.info(f"Saved {len(merged_matches)} tennis matches to cache at {TENNIS_CACHE_FILE}")


def load_tennis_from_cache() -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """
    Load tennis matches from file cache.

    Returns:
        Tuple of (matches list, metadata dict or None if cache miss)
    """
    if not TENNIS_CACHE_FILE.exists():
        logger.debug("No tennis cache file found")
        return [], None

    try:
        with open(TENNIS_CACHE_FILE) as f:
            cache_data: dict[str, Any] = json.load(f)

        matches: list[dict[str, Any]] = cache_data.get("matches", [])
        scraped_at_str = cache_data.get("scraped_at")

        if scraped_at_str:
            scraped_at = datetime.fromisoformat(scraped_at_str.replace("Z", "+00:00"))
            age_minutes = (datetime.now(timezone.utc) - scraped_at).total_seconds() / 60
        else:
            age_minutes = 9999

        cache_ttl_minutes = getattr(settings, "scraping_cache_ttl", 3600) // 60
        is_fresh = age_minutes < cache_ttl_minutes

        metadata = {
            "data_source": "cached",
            "scraped_at": scraped_at_str,
            "freshness": "fresh" if is_fresh else "stale",
            "minutes_old": int(age_minutes),
            "matches_count": len(matches),
        }

        logger.info(
            f"Loaded {len(matches)} tennis matches from cache "
            f"(age: {int(age_minutes)} min, fresh: {is_fresh})"
        )
        return matches, metadata

    except (json.JSONDecodeError, KeyError) as e:
        logger.warning(f"Failed to load tennis cache: {e}")
        return [], None


# Database-backed cache functions
async def save_matches_to_db(
    session: AsyncSession,
    matches: list[dict[str, Any]],
    sport: str = "football",
) -> int:
    """
    Save matches to database for persistence.

    Args:
        session: Database session
        matches: List of match dictionaries
        sport: Sport type (football or tennis)

    Returns:
        Number of matches saved
    """
    repo = _get_repository(session)
    result: int = await repo.save_matches(matches, sport)
    return result


async def load_matches_from_db(
    session: AsyncSession,
    sport: str = "football",
    max_age_minutes: Optional[int] = None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """
    Load matches from database cache.

    Args:
        session: Database session
        sport: Sport type to load
        max_age_minutes: Maximum age of matches (None = all)

    Returns:
        Tuple of (matches list, metadata dict or None if empty)
    """
    repo = _get_repository(session)
    matches, metadata = await repo.load_matches(sport, max_age_minutes)
    return matches, metadata


async def sync_file_cache_to_db(session: AsyncSession) -> dict[str, int]:
    """
    Sync file caches to database for persistence.

    Call this after scraping to ensure data survives deployments.

    Args:
        session: Database session

    Returns:
        Dict with counts of football and tennis matches synced
    """
    result = {"football": 0, "tennis": 0}
    repo = _get_repository(session)

    # Sync football matches
    football_matches, _ = load_matches_from_cache()
    if football_matches:
        result["football"] = await repo.save_matches(football_matches, "football")
        logger.info(f"Synced {result['football']} football matches to database")

    # Sync tennis matches
    tennis_matches, _ = load_tennis_from_cache()
    if tennis_matches:
        result["tennis"] = await repo.save_matches(tennis_matches, "tennis")
        logger.info(f"Synced {result['tennis']} tennis matches to database")

    return result


async def restore_cache_from_db(session: AsyncSession) -> dict[str, int]:
    """
    Restore file caches from database.

    Call this on startup to restore cache after deployment.

    Args:
        session: Database session

    Returns:
        Dict with counts of football and tennis matches restored
    """
    result = {"football": 0, "tennis": 0}
    repo = _get_repository(session)

    # Restore football matches
    football_matches, _ = await repo.load_matches("football")
    if football_matches:
        save_matches_to_cache(football_matches, merge=False)
        result["football"] = len(football_matches)
        logger.info(f"Restored {result['football']} football matches from database")

    # Restore tennis matches
    tennis_matches, _ = await repo.load_matches("tennis")
    if tennis_matches:
        save_tennis_to_cache(tennis_matches, merge=False)
        result["tennis"] = len(tennis_matches)
        logger.info(f"Restored {result['tennis']} tennis matches from database")

    return result


async def clear_db_cache(
    session: AsyncSession,
    sport: Optional[str] = None,
    max_age_hours: Optional[int] = None,
) -> int:
    """
    Clear database cache.

    Args:
        session: Database session
        sport: Optional sport to clear (None = all)
        max_age_hours: If set, only clear matches older than this

    Returns:
        Number of matches deleted
    """
    repo = _get_repository(session)
    if max_age_hours is not None:
        result: int = await repo.clear_old_matches(max_age_hours)
        return result
    result = await repo.clear_all(sport)
    return result
