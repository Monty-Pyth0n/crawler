
# ======================================
# Day 5: Error Handling and Automatic Retries
# ======================================

import asyncio
import time
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import Any, TypeVar

from ..exceptions import CircuitBreakerOpenError
from ..logger import crawler_logger

T = TypeVar("T")


class CircuitState(Enum):
    """Circuit breaker states.

    CLOSED   — normal operation; requests are allowed and failures are counted.
    OPEN     — the domain is blocked; requests are rejected immediately.
    HALF_OPEN — a recovery probe is in progress; a single trial request is
                allowed to test whether the domain has recovered.
    """

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """A per-domain circuit breaker that tracks error rates and temporarily
    blocks domains that fail too often.

    The breaker cycles through three states:

    * **CLOSED** — requests flow normally. Each failure increments the domain's
      error counter; once the error rate exceeds ``failure_threshold`` the
      circuit transitions to OPEN.
    * **OPEN** — the domain is blocked. Requests are rejected immediately with
      :class:`CircuitBreakerOpenError` until ``recovery_timeout`` seconds have
      elapsed, at which point the circuit moves to HALF_OPEN.
    * **HALF_OPEN** — a single trial request is allowed. If it succeeds the
      circuit returns to CLOSED; if it fails the circuit returns to OPEN and
      the recovery timeout restarts.

    Args:
        failure_threshold: Error rate (0.0–1.0) at which the circuit opens.
            The rate is computed as ``failures / (successes + failures)`` over
            the tracked window for a domain.
        recovery_timeout: Seconds to wait in the OPEN state before attempting
            recovery (transition to HALF_OPEN).
        expected_exceptions: Exception types counted as failures. Other
            exceptions propagate without being recorded as failures.
        half_open_max_calls: Maximum number of trial calls allowed while in the
            HALF_OPEN state (default 1).
    """

    def __init__(
        self,
        failure_threshold: float = 0.5,
        recovery_timeout: float = 30.0,
        expected_exceptions: tuple[type[Exception], ...] = (Exception,),
        half_open_max_calls: int = 1,
    ) -> None:
        if not 0.0 <= failure_threshold <= 1.0:
            raise ValueError("failure_threshold must be between 0.0 and 1.0")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must be greater than or equal to 0")
        if half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be greater than or equal to 1")

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exceptions = expected_exceptions
        self.half_open_max_calls = half_open_max_calls

        # Per-domain state: domain -> dict with keys:
        #   state, state_since, successes, failures, half_open_calls
        self._state: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _domain_state(self, domain: str) -> dict[str, Any]:
        """Return (creating if necessary) the state dict for ``domain``."""
        if domain not in self._state:
            self._state[domain] = {
                "state": CircuitState.CLOSED,
                "state_since": time.monotonic(),
                "successes": 0,
                "failures": 0,
                "half_open_calls": 0,
            }
        return self._state[domain]

    def _error_rate(self, st: dict[str, float]) -> float:
        total = st["successes"] + st["failures"]
        if total == 0:
            return 0.0
        return float(st["failures"]) / total

    def _should_open(self, st: dict[str, Any]) -> bool:
        """Decide whether the circuit should open based on the error rate."""
        if st["successes"] + st["failures"] == 0:
            return False
        return self._error_rate(st) >= self.failure_threshold

    def _can_attempt(self, st: dict[str, Any], now: float) -> bool:
        """Return True if a request may proceed for this domain right now."""
        state = st["state"]
        if state == CircuitState.CLOSED:
            return True
        if state == CircuitState.OPEN:
            if now - st["state_since"] >= self.recovery_timeout:
                # Transition to HALF_OPEN to allow a recovery probe.
                st["state"] = CircuitState.HALF_OPEN
                st["state_since"] = now
                st["half_open_calls"] = 0
                return True
            return False
        # HALF_OPEN: allow only a limited number of trial calls.
        return bool(st["half_open_calls"] < self.half_open_max_calls)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_state(self, domain: str) -> CircuitState:
        """Return the current circuit state for ``domain``."""
        st = self._domain_state(domain)
        # Re-evaluate OPEN -> HALF_OPEN transitions based on elapsed time.
        now = time.monotonic()
        if (
            st["state"] == CircuitState.OPEN
            and now - st["state_since"] >= self.recovery_timeout
        ):
            st["state"] = CircuitState.HALF_OPEN
            st["state_since"] = now
            st["half_open_calls"] = 0
        return CircuitState(st["state"])

    def record_success(self, domain: str) -> None:
        """Record a successful request for ``domain``.

        In CLOSED state this increments the success counter. In HALF_OPEN state
        a success closes the circuit and resets the counters.
        """
        st = self._domain_state(domain)
        if st["state"] == CircuitState.HALF_OPEN:
            st["state"] = CircuitState.CLOSED
            st["state_since"] = time.monotonic()
            st["successes"] = 0
            st["failures"] = 0
            st["half_open_calls"] = 0
            crawler_logger.info(
                "CircuitBreaker: domain %s CLOSED after successful recovery probe",
                domain,
            )
        else:
            st["successes"] += 1

    def record_failure(self, domain: str) -> None:
        """Record a failed request for ``domain``.

        In CLOSED state this increments the failure counter and may open the
        circuit. In HALF_OPEN state a failure immediately re-opens the circuit.
        """
        st = self._domain_state(domain)
        if st["state"] == CircuitState.HALF_OPEN:
            st["state"] = CircuitState.OPEN
            st["state_since"] = time.monotonic()
            st["half_open_calls"] = 0
            crawler_logger.warning(
                "CircuitBreaker: domain %s reopened after failed recovery probe",
                domain,
            )
        else:
            st["failures"] += 1
            if self._should_open(st):
                st["state"] = CircuitState.OPEN
                st["state_since"] = time.monotonic()
                crawler_logger.warning(
                    "CircuitBreaker: domain %s OPEN (error rate %.2f)",
                    domain,
                    self._error_rate(st),
                )

    def allow_request(self, domain: str) -> bool:
        """Return True if a request to ``domain`` is currently permitted.

        Has the side effect of transitioning OPEN -> HALF_OPEN when the
        recovery timeout has elapsed.
        """
        now = time.monotonic()
        st = self._domain_state(domain)
        return self._can_attempt(st, now)

    async def call(
        self,
        domain: str,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        **kwargs: Any,
    ) -> T:
        """Execute ``func(*args, **kwargs)`` if the circuit for ``domain``
        allows it, and record the outcome.

        Args:
            domain: Domain key used to track circuit state.
            func: Async callable to execute.
            *args: Positional arguments forwarded to ``func``.
            **kwargs: Keyword arguments forwarded to ``func``.

        Returns:
            The value returned by ``func``.

        Raises:
            CircuitBreakerOpenError: If the circuit is OPEN and the request is
                rejected without calling ``func``.
            Exception: Any exception raised by ``func`` propagates to the
                caller (and is recorded as a failure if it matches
                ``expected_exceptions``).
        """
        async with self._lock:
            now = time.monotonic()
            st = self._domain_state(domain)
            if not self._can_attempt(st, now):
                raise CircuitBreakerOpenError(
                    f"Circuit breaker is OPEN for domain '{domain}'; "
                    f"requests are blocked."
                )
            st["half_open_calls"] += 1

        try:
            result = await func(*args, **kwargs)
        except self.expected_exceptions as exc:
            self.record_failure(domain)
            crawler_logger.warning(
                "CircuitBreaker: domain %s recorded failure: %s", domain, exc
            )
            raise
        except Exception as exc:
            # Unexpected exceptions propagate without affecting circuit state.
            crawler_logger.warning(
                "CircuitBreaker: domain %s unexpected exception: %s", domain, exc
            )
            raise
        else:
            self.record_success(domain)
            return result

    def reset(self, domain: str | None = None) -> None:
        """Reset the circuit state.

        Args:
            domain: Domain to reset, or None to reset all domains.
        """
        if domain is None:
            self._state.clear()
            return
        if domain in self._state:
            del self._state[domain]
