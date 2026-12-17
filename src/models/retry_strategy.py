import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from ..logger import crawler_logger

# ======================================
# Day 5: Error Handling and Automatic Retries
# ======================================

T = TypeVar("T")


class RetryStrategy:
    """Manage retries with exponential backoff for asynchronous operations.

    Executes an awaitable callable repeatedly until it succeeds or the
    maximum number of retries is reached. The callable is re-invoked on
    every attempt. Only exceptions whose type is listed in ``retry_on``
    trigger a retry; when ``retry_on`` is ``None`` any exception triggers
    a retry.
    """

    def __init__(
        self,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        retry_on: list[type[BaseException]] | None = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be greater than or equal to 0")
        if backoff_factor < 0:
            raise ValueError("backoff_factor must be greater than or equal to 0")
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.retry_on = list(retry_on) if retry_on is not None else None

    def _should_retry(self, exc: BaseException) -> bool:
        """Return True if ``exc`` should trigger another attempt."""
        if self.retry_on is None:
            return True
        retry_on = self.retry_on
        return isinstance(exc, tuple(retry_on))

    def _backoff_delay(self, attempt: int) -> float:
        """Return the delay in seconds before retry number ``attempt``."""
        return self.backoff_factor ** attempt

    async def execute_with_retry(
        self,
        coro: Callable[..., Awaitable[T]],
        *args: Any,
        **kwargs: Any,
    ) -> T:
        """Execute ``coro(*args, **kwargs)`` with retries and exponential backoff.

        The callable is re-invoked on every attempt. On failure, if the
        raised exception matches ``retry_on`` (or ``retry_on`` is ``None``),
        the method waits an exponentially increasing delay and retries,
        up to ``max_retries`` times. If all attempts are exhausted, the
        last exception is re-raised.

        Args:
            coro: Async callable to execute.
            *args: Positional arguments passed to ``coro``.
            **kwargs: Keyword arguments passed to ``coro``.

        Returns:
            The value returned by ``coro`` on the first successful attempt.

        Raises:
            BaseException: The last exception raised by ``coro`` when all
                attempts have been exhausted or the error is not retryable.
        """
        last_exception: BaseException | None = None
        total_attempts = self.max_retries + 1
        for attempt in range(total_attempts):
            try:
                return await coro(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - retry policy is caller-configured
                last_exception = exc
                is_last_attempt = attempt == self.max_retries
                if not self._should_retry(exc) or is_last_attempt:
                    crawler_logger.error(
                        "RetryStrategy: giving up after %s attempt(s): %s",
                        attempt + 1,
                        exc,
                    )
                    raise
                delay = self._backoff_delay(attempt)
                crawler_logger.warning(
                    "RetryStrategy: attempt %s/%s failed with %s: %s; "
                    "retrying in %.2fs",
                    attempt + 1,
                    total_attempts,
                    type(exc).__name__,
                    exc,
                    delay,
                )
                await asyncio.sleep(delay)
        # Defensive: the loop always returns or raises above for max_retries >= 0.
        if last_exception is not None:
            raise last_exception
        raise RuntimeError("RetryStrategy exited without a result or exception")
