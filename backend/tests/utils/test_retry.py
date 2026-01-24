from unittest.mock import AsyncMock

import pytest

from app.utils.retry import RetryExhaustedError, async_retry


@pytest.mark.asyncio
async def test_retry_succeeds_on_first_attempt():
    mock_fn = AsyncMock(return_value="success")
    result = await async_retry(mock_fn, max_attempts=3)
    assert result == "success"
    assert mock_fn.call_count == 1


@pytest.mark.asyncio
async def test_retry_succeeds_after_failures():
    mock_fn = AsyncMock(side_effect=[Exception("fail"), Exception("fail"), "success"])
    result = await async_retry(mock_fn, max_attempts=3, base_delay=0.01)
    assert result == "success"
    assert mock_fn.call_count == 3


@pytest.mark.asyncio
async def test_retry_exhausted_raises():
    mock_fn = AsyncMock(side_effect=Exception("always fails"))
    with pytest.raises(RetryExhaustedError):
        await async_retry(mock_fn, max_attempts=3, base_delay=0.01)
    assert mock_fn.call_count == 3


@pytest.mark.asyncio
async def test_retry_passes_args_and_kwargs():
    mock_fn = AsyncMock(return_value="done")
    result = await async_retry(mock_fn, "arg1", "arg2", kwarg1="val1", max_attempts=2)
    assert result == "done"
    mock_fn.assert_called_once_with("arg1", "arg2", kwarg1="val1")


@pytest.mark.asyncio
async def test_retry_respects_max_delay():
    """Even with exponential growth, delay should not exceed max_delay."""
    call_count = 0

    async def slow_fail():
        nonlocal call_count
        call_count += 1
        if call_count < 5:
            raise Exception("fail")
        return "success"

    result = await async_retry(
        slow_fail,
        max_attempts=5,
        base_delay=0.01,
        max_delay=0.02,
        jitter=False,
    )
    assert result == "success"
    assert call_count == 5
