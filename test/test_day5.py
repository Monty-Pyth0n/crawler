import asyncio
from unittest.mock import patch

import pytest

from src.exceptions import (
    CrawlerTimeoutError,
    NetworkError,
    PermanentError,
    TransientError,
)
from src.http.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
)
from src.http.retry_strategy import RetryStrategy

from .mocks import _MockResponse, _MockSession

# ======================================
# Day 5: Error Handling and Automatic Retries
# ======================================

async def test_retry_strategy_success_first_attempt():
    """Test that a successful callable is returned without retries."""
    strategy = RetryStrategy(max_retries=3)

    async def coro() -> str:
        return "success"

    result = await strategy.execute_with_retry(coro)
    assert result == "success"


async def test_retry_strategy_retries_then_succeeds():
    """Test that retries occur and the eventual success is returned."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise NetworkError("temporary failure")
        return "ok"

    strategy = RetryStrategy(
        max_retries=5, backoff_factor=0.0, retry_on=[NetworkError]
    )
    result = await strategy.execute_with_retry(flaky)
    assert result == "ok"
    assert len(calls) == 3


async def test_retry_strategy_exhausts_retries():
    """Test that the last exception is re-raised when retries are exhausted."""

    async def always_fail() -> str:
        raise NetworkError("always fails")

    strategy = RetryStrategy(
        max_retries=2, backoff_factor=0.0, retry_on=[NetworkError]
    )
    with pytest.raises(NetworkError):
        await strategy.execute_with_retry(always_fail)


async def test_retry_strategy_does_not_retry_non_matching_error():
    """Test that errors not listed in retry_on are not retried."""
    calls: list[int] = []

    async def fail_permanent() -> str:
        calls.append(1)
        raise ValueError("permanent error")

    strategy = RetryStrategy(
        max_retries=3, backoff_factor=0.0, retry_on=[NetworkError]
    )
    with pytest.raises(ValueError):
        await strategy.execute_with_retry(fail_permanent)
    assert len(calls) == 1


async def test_retry_strategy_default_retries_all_exceptions():
    """Test that retry_on=None retries any exception."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        raise ValueError("transient-ish error")

    strategy = RetryStrategy(max_retries=2, backoff_factor=0.0)
    with pytest.raises(ValueError):
        await strategy.execute_with_retry(flaky)
    assert len(calls) == 3  # initial attempt + 2 retries


async def test_retry_strategy_exponential_backoff_delays():
    """Test that delays between retries grow exponentially."""
    recorded_delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded_delays.append(delay)

    async def always_fail() -> str:
        raise NetworkError("always fails")

    strategy = RetryStrategy(
        max_retries=3, backoff_factor=2.0, retry_on=[NetworkError]
    )
    with patch(
        "src.http.retry_strategy.asyncio.sleep", new=fake_sleep
    ):
        with pytest.raises(NetworkError):
            await strategy.execute_with_retry(always_fail)

    # 4 attempts total, 3 retries with delays 2**0, 2**1, 2**2
    assert recorded_delays == [1.0, 2.0, 4.0]


def test_retry_strategy_invalid_max_retries():
    """Test that negative max_retries is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(max_retries=-1)


def test_retry_strategy_invalid_backoff_factor():
    """Test that negative backoff_factor is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(backoff_factor=-1.5)


async def test_retry_strategy_per_type_max_retries():
    """Test that per-type max_retries overrides the global limit."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        raise TransientError("temporary")

    # Global max_retries=5, but TransientError limited to 2 retries (3 attempts)
    strategy = RetryStrategy(
        max_retries=5,
        backoff_factor=0.0,
        retry_on=[TransientError],
        retry_config={TransientError: {"max_retries": 2}},
    )
    with pytest.raises(TransientError):
        await strategy.execute_with_retry(flaky)
    assert len(calls) == 3  # initial + 2 retries


async def test_retry_strategy_per_type_backoff_factor():
    """Test that per-type backoff_factor overrides the global value."""
    recorded_delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded_delays.append(delay)

    async def flaky() -> str:
        raise TransientError("temporary")

    strategy = RetryStrategy(
        max_retries=3,
        backoff_factor=2.0,
        retry_on=[TransientError],
        retry_config={TransientError: {"backoff_factor": 3.0}},
    )
    with patch(
        "src.http.retry_strategy.asyncio.sleep", new=fake_sleep
    ):
        with pytest.raises(TransientError):
            await strategy.execute_with_retry(flaky)

    # 3 retries with delays 3**0, 3**1, 3**2
    assert recorded_delays == [1.0, 3.0, 9.0]


def test_retry_strategy_per_type_invalid_max_retries():
    """Test that negative per-type max_retries is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(
            max_retries=3,
            retry_config={TransientError: {"max_retries": -1}},
        )


def test_retry_strategy_per_type_invalid_backoff_factor():
    """Test that negative per-type backoff_factor is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(
            max_retries=3,
            retry_config={TransientError: {"backoff_factor": -1.0}},
        )


def test_circuit_breaker_closed_by_default():
    """A fresh circuit breaker starts in CLOSED state and allows requests."""
    cb = CircuitBreaker()
    assert cb.get_state("example.com") == CircuitState.CLOSED
    assert cb.allow_request("example.com") is True


def test_circuit_breaker_records_success_and_failure():
    """record_success / record_failure update counters without opening."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_success("example.com")
    cb.record_success("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.CLOSED


def test_circuit_breaker_opens_after_threshold():
    """Once the error rate reaches failure_threshold, the circuit opens."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN


async def test_circuit_breaker_rejects_when_open():
    """While OPEN, allow_request returns False and call raises."""
    cb = CircuitBreaker(failure_threshold=0.5, recovery_timeout=60.0)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN
    assert cb.allow_request("example.com") is False

    async def fail():
        raise ValueError("boom")

    with pytest.raises(CircuitBreakerOpenError):
        await cb.call("example.com", fail)


async def test_circuit_breaker_recovers_after_timeout():
    """After recovery_timeout, OPEN transitions to HALF_OPEN and can close."""
    cb = CircuitBreaker(failure_threshold=1.0, recovery_timeout=0.01)
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    await asyncio.sleep(0.02)

    async def succeed() -> str:
        return "ok"

    assert cb.allow_request("example.com") is True
    assert cb.get_state("example.com") == CircuitState.HALF_OPEN
    result = await cb.call("example.com", succeed)
    assert result == "ok"
    assert cb.get_state("example.com") == CircuitState.CLOSED


async def test_circuit_breaker_half_open_failure_reopens():
    """A failed HALF_OPEN probe immediately re-opens the circuit."""
    cb = CircuitBreaker(failure_threshold=1.0, recovery_timeout=0.01)
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    await asyncio.sleep(0.02)
    assert cb.get_state("example.com") == CircuitState.HALF_OPEN

    async def fail() -> str:
        raise ValueError("boom")

    with pytest.raises(ValueError):
        await cb.call("example.com", fail)
    assert cb.get_state("example.com") == CircuitState.OPEN


def test_circuit_breaker_per_domain_independence():
    """Opening the circuit for one domain does not block another."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("bad.com")
    cb.record_failure("bad.com")
    assert cb.get_state("bad.com") == CircuitState.OPEN
    assert cb.get_state("good.com") == CircuitState.CLOSED
    assert cb.allow_request("good.com") is True


async def test_circuit_breaker_call_records_outcome():
    """call() records success and failure outcomes automatically."""
    cb = CircuitBreaker(failure_threshold=0.5)

    async def succeed() -> str:
        return "ok"

    async def fail() -> str:
        raise ValueError("boom")

    result = await cb.call("example.com", succeed)
    assert result == "ok"
    assert cb.get_state("example.com") == CircuitState.CLOSED

    with pytest.raises(ValueError):
        await cb.call("example.com", fail)
    # 1 success + 1 failure = 0.5 error rate >= 0.5 threshold -> OPEN
    assert cb.get_state("example.com") == CircuitState.OPEN


async def test_circuit_breaker_unexpected_exception_does_not_record():
    """Exceptions not in expected_exceptions propagate without affecting state."""
    cb = CircuitBreaker(
        failure_threshold=0.5, expected_exceptions=(ValueError,)
    )

    async def raise_type_error() -> str:
        raise TypeError("not expected")

    with pytest.raises(TypeError):
        await cb.call("example.com", raise_type_error)
    assert cb.get_state("example.com") == CircuitState.CLOSED


def test_circuit_breaker_reset():
    """reset() clears the circuit state for a domain or all domains."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    cb.reset("example.com")
    assert cb.get_state("example.com") == CircuitState.CLOSED

    cb.record_failure("a.com")
    cb.record_failure("a.com")
    cb.record_failure("b.com")
    cb.record_failure("b.com")
    cb.reset()
    assert cb.get_state("a.com") == CircuitState.CLOSED
    assert cb.get_state("b.com") == CircuitState.CLOSED


def test_circuit_breaker_invalid_threshold():
    """Invalid constructor arguments are rejected."""
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=1.5)
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=-0.1)
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout=-1.0)
    with pytest.raises(ValueError):
        CircuitBreaker(half_open_max_calls=0)


async def test_async_crawler_circuit_breaker_blocks_domain(crawler_factory):
    """AsyncCrawler with circuit breaker blocks requests to a failing domain."""
    from unittest.mock import MagicMock

    from aiohttp import ClientResponseError

    cb = CircuitBreaker(failure_threshold=1.0)
    crawler = await crawler_factory(max_concurrent=5, circuit_breaker=cb)

    response = _MockResponse(
        status=503,
        raise_for_status_side_effect=ClientResponseError(
            request_info=MagicMock(), history=(), status=503
        )
    )
    session = _MockSession(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        # First failing request opens the circuit
        # (1 failure / 1 total = 1.0 >= 1.0)
        with pytest.raises(TransientError):
            await crawler.fetch_url("https://bad.com/page")
        assert cb.get_state("bad.com") == CircuitState.OPEN

        # Circuit is now OPEN: subsequent requests are rejected
        # before any HTTP call
        with pytest.raises(CircuitBreakerOpenError):
            await crawler.fetch_url("https://bad.com/page2")


async def test_retry_on_timeout():
    """Test retries on timeouts."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 2:
            raise CrawlerTimeoutError("timeout")
        return "ok"

    strategy = RetryStrategy(
        max_retries=5, backoff_factor=0.0, retry_on=[CrawlerTimeoutError]
    )
    result = await strategy.execute_with_retry(flaky)
    assert result == "ok"
    assert len(calls) == 2


async def test_retry_on_503():
    """Test retries on 503 Service Unavailable."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 2:
            raise TransientError("503 Service Unavailable")
        return "ok"

    strategy = RetryStrategy(
        max_retries=5, backoff_factor=0.0, retry_on=[TransientError]
    )
    result = await strategy.execute_with_retry(flaky)
    assert result == "ok"
    assert len(calls) == 2


async def test_404_not_retried():
    """Verify that 404 errors are not retried (PermanentError)."""
    calls: list[int] = []

    async def fail_404() -> str:
        calls.append(1)
        raise PermanentError("404 Not Found")

    strategy = RetryStrategy(
        max_retries=3, backoff_factor=0.0, retry_on=[TransientError]
    )
    with pytest.raises(PermanentError):
        await strategy.execute_with_retry(fail_404)
    assert len(calls) == 1  # no retries for permanent errors


async def test_error_statistics_tracked():
    """Verify error statistics are tracked correctly."""
    strategy = RetryStrategy(max_retries=3, backoff_factor=0.0)

    async def flaky() -> str:
        raise TransientError("always fails")

    with pytest.raises(TransientError):
        await strategy.execute_with_retry(flaky)

    stats = strategy.stats.snapshot()
    assert stats["total_attempts"] == 4  # 1 initial + 3 retries
    assert stats["total_errors"] == 4
    assert stats["errors_by_type"]["TransientError"] == 4
    assert stats["successful_retries"] == 0


async def test_successful_retries_statistic():
    """Verify successful retries are counted in statistics."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise NetworkError("temporary")
        return "ok"

    strategy = RetryStrategy(max_retries=5, backoff_factor=0.0)
    result = await strategy.execute_with_retry(flaky)
    assert result == "ok"
    stats = strategy.stats.snapshot()
    assert stats["total_attempts"] == 3
    assert stats["total_errors"] == 2
    assert stats["successful_retries"] == 1
