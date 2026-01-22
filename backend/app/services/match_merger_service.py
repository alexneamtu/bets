"""
Match Merger Service - Combines SofaScore match data with Superbet odds.

SofaScore provides accurate metadata (teams, leagues, kickoff times).
Superbet provides odds for betting.

This service merges both sources using fuzzy team name matching.
"""

import logging
import unicodedata
from typing import Any, Optional

logger = logging.getLogger(__name__)


def _normalize_name(name: str) -> str:
    """
    Normalize team/player name for fuzzy matching.

    - Remove accents
    - Convert to lowercase
    - Remove common suffixes (FC, SC, etc.)
    - Strip whitespace
    """
    # Remove accents
    normalized = unicodedata.normalize("NFKD", name)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))

    # Lowercase and strip
    normalized = normalized.lower().strip()

    # Remove common football suffixes
    suffixes = [
        " fc",
        " sc",
        " cf",
        " ac",
        " fk",
        " sk",
        " afc",
        " sfc",
        " united",
        " city",
        " town",
        " athletic",
        " rovers",
        " bucuresti",
        " bucharest",
        " bucureşti",
        " 1",
        " ii",
        " b",
        " u23",
        " u21",
        " u19",
    ]
    for suffix in suffixes:
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)].strip()

    # Remove common prefixes
    prefixes = ["fc ", "sc ", "cf ", "ac ", "fk ", "sk ", "afc ", "fcs "]
    for prefix in prefixes:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :].strip()

    return normalized


def _calculate_similarity(name1: str, name2: str) -> float:
    """
    Calculate similarity score between two names (0.0 to 1.0).

    Uses multiple strategies:
    1. Exact match after normalization
    2. One contains the other
    3. First word match
    4. Character-level similarity (Jaccard)
    """
    norm1 = _normalize_name(name1)
    norm2 = _normalize_name(name2)

    # Exact match
    if norm1 == norm2:
        return 1.0

    # One contains the other
    if norm1 in norm2 or norm2 in norm1:
        # Score based on length ratio
        min_len = min(len(norm1), len(norm2))
        max_len = max(len(norm1), len(norm2))
        if max_len > 0:
            return 0.8 + (0.2 * min_len / max_len)

    # First word match (e.g., "Dinamo" matches "Dinamo Bucuresti")
    words1 = norm1.split()
    words2 = norm2.split()
    if words1 and words2:
        if words1[0] == words2[0] and len(words1[0]) >= 3:
            return 0.7

    # Character-level Jaccard similarity for short names
    if len(norm1) >= 3 and len(norm2) >= 3:
        set1 = set(norm1)
        set2 = set(norm2)
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        if union > 0:
            jaccard = intersection / union
            if jaccard >= 0.6:
                return jaccard * 0.6  # Cap at 0.6 for character similarity

    return 0.0


def _find_best_odds_match(
    sofascore_match: dict[str, Any],
    superbet_odds: list[dict[str, Any]],
    sport: str = "football",
) -> Optional[dict[str, Any]]:
    """
    Find the best matching odds from Superbet for a SofaScore match.

    Returns the Superbet odds data if a good match is found, None otherwise.
    """
    if sport == "tennis":
        ss_home = sofascore_match.get("player1", "")
        ss_away = sofascore_match.get("player2", "")
    else:
        ss_home = sofascore_match.get("home_team", "")
        ss_away = sofascore_match.get("away_team", "")

    best_match = None
    best_score = 0.0

    for odds_data in superbet_odds:
        if sport == "tennis":
            sb_home = odds_data.get("player1", "")
            sb_away = odds_data.get("player2", "")
        else:
            sb_home = odds_data.get("home_team", "")
            sb_away = odds_data.get("away_team", "")

        # Calculate similarity scores for both teams
        home_sim = _calculate_similarity(ss_home, sb_home)
        away_sim = _calculate_similarity(ss_away, sb_away)

        # Combined score (both teams must match reasonably well)
        combined_score = min(home_sim, away_sim)

        if combined_score > best_score and combined_score >= 0.5:
            best_score = combined_score
            best_match = odds_data

    if best_match:
        logger.debug(f"Matched '{ss_home}' vs '{ss_away}' with score {best_score:.2f}")

    return best_match


def merge_football_matches(
    sofascore_matches: list[dict[str, Any]],
    superbet_odds: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Merge SofaScore football matches with Superbet odds.

    SofaScore provides: teams, league, kickoff (correct data)
    Superbet provides: odds (for betting)

    Returns merged match data with correct metadata and odds.
    """
    merged = []
    matched_count = 0
    unmatched_count = 0

    for ss_match in sofascore_matches:
        # Skip non-scheduled matches
        status = ss_match.get("status", "")
        if status not in ("scheduled", "notstarted", ""):
            continue

        # Find matching odds from Superbet
        odds_match = _find_best_odds_match(ss_match, superbet_odds, sport="football")

        if odds_match:
            # Merge: SofaScore metadata + Superbet odds
            sofascore_id = ss_match.get("sofascore_id")
            merged_match = {
                "match_id": sofascore_id,  # Use SofaScore ID as primary ID
                "sofascore_id": sofascore_id,
                "home_team": ss_match.get("home_team"),
                "away_team": ss_match.get("away_team"),
                "league": ss_match.get("league"),  # From SofaScore (correct)
                "kickoff": ss_match.get("kickoff"),  # From SofaScore
                "sport": "football",
                "status": ss_match.get("status", "scheduled"),
                # Odds from Superbet
                "home_win_odds": odds_match.get("home_win_odds"),
                "draw_odds": odds_match.get("draw_odds"),
                "away_win_odds": odds_match.get("away_win_odds"),
                # Keep original Superbet match_id for reference
                "superbet_match_id": odds_match.get("match_id"),
            }
            merged.append(merged_match)
            matched_count += 1
        else:
            unmatched_count += 1
            logger.debug(
                f"No Superbet odds found for: {ss_match.get('home_team')} vs "
                f"{ss_match.get('away_team')} ({ss_match.get('league')})"
            )

    logger.info(
        f"Football merge: {matched_count} matched, {unmatched_count} unmatched "
        f"(SofaScore: {len(sofascore_matches)}, Superbet: {len(superbet_odds)})"
    )

    return merged


def merge_tennis_matches(
    sofascore_matches: list[dict[str, Any]],
    superbet_odds: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Merge SofaScore tennis matches with Superbet odds.

    Returns merged match data with correct metadata and odds.
    """
    merged = []
    matched_count = 0
    unmatched_count = 0

    for ss_match in sofascore_matches:
        # Skip non-scheduled matches
        status = ss_match.get("status", "")
        if status not in ("scheduled", "notstarted", ""):
            continue

        # Find matching odds from Superbet
        odds_match = _find_best_odds_match(ss_match, superbet_odds, sport="tennis")

        if odds_match:
            # Merge: SofaScore metadata + Superbet odds
            sofascore_id = ss_match.get("sofascore_id")
            merged_match = {
                "match_id": sofascore_id,  # Use SofaScore ID as primary ID
                "sofascore_id": sofascore_id,
                "player1": ss_match.get("player1"),
                "player2": ss_match.get("player2"),
                "tournament": ss_match.get("tournament"),  # From SofaScore
                "kickoff": ss_match.get("kickoff"),
                "sport": "tennis",
                "status": ss_match.get("status", "scheduled"),
                # Odds from Superbet
                "player1_odds": odds_match.get("player1_odds"),
                "player2_odds": odds_match.get("player2_odds"),
                # Keep original Superbet match_id for reference
                "superbet_match_id": odds_match.get("match_id"),
            }
            merged.append(merged_match)
            matched_count += 1
        else:
            unmatched_count += 1
            logger.debug(
                f"No Superbet odds found for: {ss_match.get('player1')} vs "
                f"{ss_match.get('player2')} ({ss_match.get('tournament')})"
            )

    logger.info(
        f"Tennis merge: {matched_count} matched, {unmatched_count} unmatched "
        f"(SofaScore: {len(sofascore_matches)}, Superbet: {len(superbet_odds)})"
    )

    return merged


def merge_all_matches(
    sofascore_data: dict[str, list[dict[str, Any]]],
    superbet_data: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    """
    Merge all matches from SofaScore and Superbet.

    Args:
        sofascore_data: {'football': [...], 'tennis': [...]}
        superbet_data: {'football': [...], 'tennis': [...]}

    Returns:
        {'football': [...merged...], 'tennis': [...merged...]}
    """
    return {
        "football": merge_football_matches(
            sofascore_data.get("football", []),
            superbet_data.get("football", []),
        ),
        "tennis": merge_tennis_matches(
            sofascore_data.get("tennis", []),
            superbet_data.get("tennis", []),
        ),
    }
