"""Scheduled jobs for the betting optimizer."""

from app.jobs.daily_value_bets_job import schedule_daily_value_bets_job
from app.jobs.match_refresh_job import schedule_match_refresh_job
from app.jobs.results_checker_job import schedule_results_checker_job

__all__ = [
    "schedule_daily_value_bets_job",
    "schedule_match_refresh_job",
    "schedule_results_checker_job",
]
