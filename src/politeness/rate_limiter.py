import asyncio
import time

from ..logger import crawler_logger

# ======================================
# Day 4: Rate Limiting and Politeness Rules
# ======================================

class RateLimiter:
    """Async rate limiter that restricts request frequency.

    Supports per-domain rate limiting when per_domain=True,
    or a single global limit when per_domain=False.
    """

    def __init__(
        self,
        requests_per_second: float = 1.0,
        per_domain: bool = True
    ) -> None:
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be greater than 0")
        self.requests_per_second = requests_per_second
        self.per_domain = per_domain
        self._min_interval = 1.0 / requests_per_second
        self._next_allowed_time: dict[str, float] = {}
        self._global_next_allowed_time: float = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self, domain: str | None = None) -> None:
        """Wait until a request is allowed for the given domain (or globally)."""
        while True:
            async with self._lock:
                now = time.monotonic()
                if self.per_domain:
                    key = domain if domain is not None else "__global__"
                    next_allowed = self._next_allowed_time.get(key, 0.0)
                else:
                    next_allowed = self._global_next_allowed_time

                if now >= next_allowed:
                    if self.per_domain:
                        self._next_allowed_time[key] = now + self._min_interval
                    else:
                        self._global_next_allowed_time = now + self._min_interval
                    crawler_logger.debug(
                        f"RateLimiter: request allowed for "
                        f"{key if self.per_domain else 'global'}"
                    )
                    return
                wait_time = next_allowed - now

            await asyncio.sleep(wait_time)
