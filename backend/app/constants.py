"""Shared constants used across the application."""

# Confidence thresholds (used in main.py and frontend)
CONFIDENCE_THRESHOLD_HIGH = 0.10
CONFIDENCE_THRESHOLD_MEDIUM = 0.05

# EV thresholds (used in ev_calculator and frontend)
MIN_EDGE_BET = 5.0
MIN_EDGE_CONSIDER = 2.0

# Color mappings for recommendations
RECOMMENDATION_COLORS = {
    "BET": "success",
    "CONSIDER": "warning",
    "SKIP": "danger"
}
