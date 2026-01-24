"""Shared constants used across the application."""

# Confidence thresholds (used in main.py and frontend)
CONFIDENCE_THRESHOLD_HIGH = 0.10
CONFIDENCE_THRESHOLD_MEDIUM = 0.05

# EV thresholds (used in ev_calculator and frontend)
MIN_EDGE_BET = 5.0
MIN_EDGE_CONSIDER = 2.0

# Color mappings for recommendations
RECOMMENDATION_COLORS = {"BET": "success", "CONSIDER": "warning", "SKIP": "danger"}

# Betting stake constants (in RON)
DEFAULT_TICKET_STAKE_RON = 10.0
RECOMMENDED_TICKET_STAKE_RON = 20.0
SYSTEM_BET_STAKE_PER_COMBO_RON = 5.0

# Algorithm thresholds for accumulator selection
MIN_ACCUMULATOR_PROBABILITY = 0.45  # Minimum probability for accumulatable bets
MAX_ACCUMULATOR_LEG_ODDS = 2.5  # Maximum odds for individual legs
MIN_COMBINED_ODDS_TARGET = 5.0  # Target minimum combined odds (for football)
MAX_ACCUMULATOR_LEGS = 4  # Maximum legs in accumulator
FALLBACK_MIN_PROBABILITY = 0.40  # Lower threshold for fallback selection
FALLBACK_MAX_ODDS = 3.0  # Higher odds allowed for fallback

# Value-based filtering (reject heavy favorites with low value)
MIN_LEG_ODDS = 1.40  # Minimum odds per leg - reject heavy favorites
MIN_TICKET_COMBINED_ODDS = 2.0  # Minimum combined odds for any ticket

# Kelly Criterion constants
KELLY_FRACTION = 0.25  # Use quarter-Kelly for safety
MAX_STAKE_PERCENT = 0.05  # Never stake more than 5% of bankroll

# Tennis edge threshold
MIN_TENNIS_EDGE_PERCENT = 4.0
