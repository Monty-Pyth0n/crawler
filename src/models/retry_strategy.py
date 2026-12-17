import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from ..logger import error_logger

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

    Per-error-type configuration can be supplied via ``retry_config``,
    mapping an exception type to ``{"max_retries": int, "backoff_factor":
    float}``. Values not specified for a given error type fall back to the
    global ``max_retries`` / ``backoff_factor``.
    """

    def __init__(
        self,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        retry_on: list[type[BaseException]] | None = None,
        retry_config: dict[type[BaseException], dict[str, Any]] | None = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be greater than or equal to 0")
        if backoff_factor < 0:
            raise ValueError("backoff_factor must be greater than or equal to 0")
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.retry_on = list(retry_on) if retry_on is not None else None
        self.retry_config: dict[type[BaseException], dict[str, Any]] = (
            dict(retry_config) if retry_config is not None else {}
        )
        for exc_type, cfg in self.retry_config.items():
            if "max_retries" in cfg and cfg["max_retries"] < 0:
                raise ValueError(
                    f"max_retries for {exc_type.__name__} must be >= 0"
                )
            if "backoff_factor" in cfg and cfg["backoff_factor"] < 0:
                raise ValueError(
                    f"backoff_factor for {exc_type.__name__} must be >= 0"
                )

    def _should_retry(self, exc: BaseException) -> bool:
        """Return True if ``exc`` should trigger another attempt."""
        if self.retry_on is None:
            return True
        retry_on = self.retry_on
        return isinstance(exc, tuple(retry_on))

    def _config_for(self, exc: BaseException) -> dict[str, Any]:
        """Return the per-type config dict for ``exc`` (may be empty)."""
        for exc_type, cfg in self.retry_config.items():
            if isinstance(exc, exc_type):
                return cfg
        return {}

    def _max_retries_for(self, exc: BaseException) -> int:
        """Return the effective max_retries for ``exc``."""
        cfg = self._config_for(exc)
        return cfg.get("max_retries", self.max_retries)

    def _backoff_factor_for(self, exc: BaseException) -> float:
        """Return the effective backoff_factor for ``exc``."""
        cfg = self._config_for(exc)
        return cfg.get("backoff_factor", self.backoff_factor)

    def _backoff_delay(self, attempt: int, exc: BaseException) -> float:
        """Return the delay in seconds before retry number ``attempt``."""
        return self._backoff_factor_for(exc) ** attempt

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
        up to ``max_retries`` times (or the per-type limit when configured).
        If all attempts are exhausted, the last exception is re-raised.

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
        attempt = 0
        while True:
            try:
                result = await coro(*args, **kwargs)
            except Exception as exc:
                max_retries = self._max_retries_for(exc)
                is_last_attempt = attempt >= max_retries
                # Extract a URL from the call arguments, if present, for
                # detailed error logging
                url = next(
                    (
                        str(a)
                        for a in args
                        if isinstance(a, str) and a.startswith(("http://", "https://"))
                    ),
                    "",
                )
                if not self._should_retry(exc) or is_last_attempt:
                    error_logger.error(
                        "RetryStrategy: giving up after %s attempt(s) for %s; "
                        "error_type=%s; error=%s; final_result=failure",
                        attempt + 1,
                        url or "<unknown>",
                        type(exc).__name__,
                        exc,
                    )
                    raise
                delay = self._backoff_delay(attempt, exc)
                error_logger.warning(
                    "RetryStrategy: attempt %s/%s for %s failed; "
                    "error_type=%s; error=%s; retrying in %.2fs",
                    attempt + 1,
                    max_retries + 1,
                    url or "<unknown>",
                    type(exc).__name__,
                    exc,
                    delay,
                )
                await asyncio.sleep(delay)
                attempt += 1
            else:
                # Successful attempt — log final result
                url = next(
                    (
                        str(a)
                        for a in args
                        if isinstance(a, str) and a.startswith(("http://", "https://"))
                    ),
                    "",
                )
                error_logger.info(
                    "RetryStrategy: succeeded for %s on attempt %s; "
                    "final_result=success",
                    url or "<unknown>",
                    attempt + 1,
                )
                return result
