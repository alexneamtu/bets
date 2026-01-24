"""Retry utilities with exponential backoff."""

import asyncio
import logging
import random
from typing import Any, Callable

logger = logging.getLogger(__name__)


class RetryExhaustedError(Exception):
    """Raised when all retry attempts are exhausted."""

    pass


async def async_retry(
    fn: Callable[..., Any],
    *args: Any,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    **kwargs: Any,
) -> Any:
    """
    Retry an async function with exponential backoff.

    Args:
        fn: Async function to call
        *args: Positional arguments to pass to fn
        max_attempts: Maximum number of attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential backoff
        jitter: Add random jitter to delay
        retryable_exceptions: Exceptions that trigger retry
        **kwargs: Keyword arguments to pass to fn

    Returns:
        Result from successful function call

    Raises:
        RetryExhaustedError: When all attempts fail
    """
    last_exception: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            return await fn(*args, **kwargs)
        except retryable_exceptions as e:
            last_exception = e

            if attempt == max_attempts:
                logger.warning(f"Retry exhausted after {max_attempts} attempts: {e}")
                raise RetryExhaustedError(f"Failed after {max_attempts} attempts") from e

            # Calculate delay with exponential backoff
            delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)

            # Add jitter (±25%)
            if jitter:
                delay = delay * (0.75 + random.random() * 0.5)

            logger.info(
                f"Attempt {attempt}/{max_attempts} failed: {e}. " f"Retrying in {delay:.2f}s..."
            )
            await asyncio.sleep(delay)

    # Should not reach here, but just in case
    raise RetryExhaustedError("Unexpected retry exhaustion") from last_exception
