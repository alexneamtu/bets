"""Simple file-based cache for scraped matches."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

# Cache file location
CACHE_DIR = Path(settings.data_dir if hasattr(settings, "data_dir") else "/tmp")
CACHE_FILE = CACHE_DIR / "scraped_matches.json"


def save_matches_to_cache(matches: list[dict[str, Any]]) -> None:
    """Save scraped matches to file cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    cache_data = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "matches_count": len(matches),
        "matches": matches,
    }

    with open(CACHE_FILE, "w") as f:
        json.dump(cache_data, f, indent=2, default=str)

    logger.info(f"Saved {len(matches)} matches to cache at {CACHE_FILE}")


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
            cache_data = json.load(f)

        matches = cache_data.get("matches", [])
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
