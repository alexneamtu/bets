"""Job status tracking service for long-running operations."""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Coroutine

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    """Status of a background job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class JobInfo:
    """Information about a background job."""

    job_id: str
    status: JobStatus
    progress: int = 0  # 0-100
    message: str = ""
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


# In-memory job storage
_jobs: dict[str, JobInfo] = {}
_running_tasks: dict[str, asyncio.Task[None]] = {}


def create_job() -> JobInfo:
    """Create a new job and return its info."""
    job_id = str(uuid.uuid4())[:8]
    job = JobInfo(
        job_id=job_id,
        status=JobStatus.PENDING,
    )
    _jobs[job_id] = job
    logger.info(f"Created job {job_id}")
    return job


def get_job(job_id: str) -> JobInfo | None:
    """Get job info by ID."""
    return _jobs.get(job_id)


def update_job_progress(job_id: str, progress: int, message: str = "") -> None:
    """Update job progress."""
    job = _jobs.get(job_id)
    if job:
        job.progress = progress
        job.message = message
        logger.debug(f"Job {job_id}: {progress}% - {message}")


def complete_job(job_id: str, result: dict[str, Any] | None = None) -> None:
    """Mark job as completed."""
    job = _jobs.get(job_id)
    if job:
        job.status = JobStatus.COMPLETED
        job.progress = 100
        job.completed_at = datetime.now(timezone.utc)
        job.result = result or {}
        logger.info(f"Job {job_id} completed")


def fail_job(job_id: str, error: str) -> None:
    """Mark job as failed."""
    job = _jobs.get(job_id)
    if job:
        job.status = JobStatus.FAILED
        job.completed_at = datetime.now(timezone.utc)
        job.error = error
        logger.error(f"Job {job_id} failed: {error}")


async def run_job_async(
    job_id: str,
    task_func: Callable[[str], Coroutine[Any, Any, dict[str, Any]]],
) -> None:
    """Run a job function asynchronously."""
    job = _jobs.get(job_id)
    if not job:
        return

    job.status = JobStatus.RUNNING
    job.started_at = datetime.now(timezone.utc)

    try:
        result = await task_func(job_id)
        complete_job(job_id, result)
    except Exception as e:
        fail_job(job_id, str(e))
        logger.exception(f"Job {job_id} failed with error")


def start_job(
    task_func: Callable[[str], Coroutine[Any, Any, dict[str, Any]]],
) -> JobInfo:
    """Create and start a background job."""
    job = create_job()
    task = asyncio.create_task(run_job_async(job.job_id, task_func))
    _running_tasks[job.job_id] = task
    return job


def cleanup_old_jobs(max_age_seconds: int = 3600) -> int:
    """Remove jobs older than max_age_seconds. Returns count removed."""
    now = datetime.now(timezone.utc)
    to_remove = []

    for job_id, job in _jobs.items():
        if job.completed_at:
            age = (now - job.completed_at).total_seconds()
            if age > max_age_seconds:
                to_remove.append(job_id)

    for job_id in to_remove:
        del _jobs[job_id]
        _running_tasks.pop(job_id, None)

    return len(to_remove)
