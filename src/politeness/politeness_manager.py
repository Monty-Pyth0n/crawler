import asyncio
import random
import time
from urllib.parse import urlparse

from ..logger import crawler_logger
from .rate_limiter import RateLimiter
from .robots_parser import RobotsParser

# ======================================
# Day 4: Rate Limiting and Politeness Rules
# ======================================

class PolitenessManager:
    """Manages politeness rules for web crawling.

    Encapsulates all politeness-related concerns so that AsyncCrawler
    does not need to know how they are implemented:

    - Rate limiting (via :class:`RateLimiter`)
    - Robots.txt compliance (via :class:`RobotsParser`)
    - User-Agent rotation
    - Crawl-delay enforcement from robots.txt
    - Configurable min_delay and jitter
    - Exponential backoff based on per-domain error count
    - Per-domain locks for concurrency safety
    - Rate monitoring statistics
    """

    def __init__(
        self,
        rate_limiter: RateLimiter | None = None,
        robots_parser: RobotsParser | None = None,
        user_agent: str = "*",
        user_agents: list[str] | None = None,
        rotate_user_agent: bool = False,
        min_delay: float = 0.0,
        jitter: float = 0.0,
        respect_robots: bool = False,
    ) -> None:
        self.rate_limiter = rate_limiter
        self.robots_parser = robots_parser
        self.respect_robots = respect_robots

        # User-Agent configuration
        self.user_agent = user_agent
        self.rotate_user_agent = rotate_user_agent
        self._user_agent_index = 0
        self._user_agent_lock = asyncio.Lock()
        if user_agents is not None:
            self._user_agents: list[str] | None = list(user_agents)
        elif rotate_user_agent:
            self._user_agents = [user_agent]
        else:
            self._user_agents = None

        # Delay configuration
        self.min_delay = min_delay
        self.jitter = jitter

        # Per-domain state
        self._last_request_time: dict[str, float] = {}
        self._domain_locks: dict[str, asyncio.Lock] = {}
        self._domain_locks_lock = asyncio.Lock()
        self._error_count: dict[str, int] = {}

        # Monitoring state
        self._request_count = 0
        self._request_times: list[float] = []
        self._delay_samples: list[float] = []
        self._robots_blocked_count = 0
        self._max_samples = 1000  # cap to avoid unbounded growth

    # ------------------------------------------------------------------
    # User-Agent
    # ------------------------------------------------------------------

    async def get_user_agent(self) -> str:
        """Return the User-Agent to use for the next request.

        If rotation is enabled, cycle through the configured user agents.
        Otherwise return the single configured user agent.
        """
        if self.rotate_user_agent and self._user_agents:
            async with self._user_agent_lock:
                ua = self._user_agents[self._user_agent_index % len(self._user_agents)]
                self._user_agent_index += 1
                return ua
        return self.user_agent

    # ------------------------------------------------------------------
    # Rate Limiting
    # ------------------------------------------------------------------

    async def acquire_rate_limit(self, domain: str) -> None:
        """Apply rate limiting for the given domain."""
        if self.rate_limiter is not None:
            await self.rate_limiter.acquire(domain)

    # ------------------------------------------------------------------
    # Robots.txt
    # ------------------------------------------------------------------

    async def check_robots_and_apply_crawl_delay(
        self,
        url: str,
        user_agent: str,
        domain: str,
        base_url: str,
    ) -> None:
        """Check robots.txt and apply crawl-delay if needed.

        Raises:
            PermissionError: If the URL is blocked by robots.txt.
        """
        if not self.respect_robots or self.robots_parser is None:
            return

        try:
            await self.robots_parser.fetch_robots(base_url)
            if not self.robots_parser.can_fetch(url, user_agent):
                crawler_logger.warning(f"Blocked by robots.txt: {url}")
                self._robots_blocked_count += 1
                raise PermissionError(f"Blocked by robots.txt: {url}")
            # Apply crawl-delay from robots.txt
            crawl_delay = self.robots_parser.get_crawl_delay_for_domain(domain)
            if crawl_delay and crawl_delay > 0:
                domain_lock = await self.get_domain_lock(domain)
                async with domain_lock:
                    now = time.monotonic()
                    last_time = self._last_request_time.get(domain, 0)
                    elapsed = now - last_time
                    if elapsed < crawl_delay:
                        await asyncio.sleep(crawl_delay - elapsed)
                    self._last_request_time[domain] = time.monotonic()
        except PermissionError:
            raise
        except Exception as exc:
            # If robots.txt cannot be fetched, allow crawling
            crawler_logger.warning(
                f"Could not fetch robots.txt for {domain}: {exc}"
            )

    # ------------------------------------------------------------------
    # Delays (min_delay, jitter, backoff)
    # ------------------------------------------------------------------

    async def apply_delays(self, domain: str) -> None:
        """Apply min_delay, jitter, crawl-delay, and exponential backoff.

        Uses per-domain locks to protect shared state from concurrent access.
        """
        if self.min_delay <= 0 and self.jitter <= 0:
            return

        domain_lock = await self.get_domain_lock(domain)
        async with domain_lock:
            now = time.monotonic()
            last_time = self._last_request_time.get(domain, 0)
            elapsed = now - last_time

            # Calculate base delay: max of min_delay
            # and any remaining crawl-delay
            base_delay = self.min_delay
            if self.respect_robots and self.robots_parser is not None:
                crawl_delay = self.robots_parser.get_crawl_delay_for_domain(domain)
                if crawl_delay and crawl_delay > base_delay:
                    base_delay = crawl_delay

            # Apply exponential backoff based on error count
            error_count = self._error_count.get(domain, 0)
            if error_count > 0:
                backoff = min(2 ** error_count, 60)  # Cap at 60 seconds
                base_delay = max(base_delay, backoff)

            if elapsed < base_delay:
                await asyncio.sleep(base_delay - elapsed)

            # Add jitter (random delay)
            if self.jitter > 0:
                jitter_delay = random.uniform(0, self.jitter)
                await asyncio.sleep(jitter_delay)

            self._last_request_time[domain] = time.monotonic()


    # ------------------------------------------------------------------
    # Error counting (exponential backoff)
    # ------------------------------------------------------------------

    def reset_error_count(self, domain: str) -> None:
        """Reset error count for a domain (called on successful request)."""
        self._error_count[domain] = 0

    def increment_error_count(self, domain: str) -> None:
        """Increment error count for a domain (called on failed request)."""
        self._error_count[domain] = self._error_count.get(domain, 0) + 1

    # ------------------------------------------------------------------
    # Timing recording (monitoring)
    # ------------------------------------------------------------------

    async def record_timing(self, domain: str) -> float:
        """Record inter-request delay for monitoring.

        Uses per-domain locks to protect shared state.

        Returns:
            The current monotonic time, for use by the caller.
        """
        domain_lock = await self.get_domain_lock(domain)
        async with domain_lock:
            now = time.monotonic()
            last_time = self._last_request_time.get(domain, 0)
            if last_time > 0:
                delay = now - last_time
                self._delay_samples.append(delay)
                if len(self._delay_samples) > self._max_samples:
                    self._delay_samples = self._delay_samples[-self._max_samples:]
            self._last_request_time[domain] = now
            return now

    def record_request(self, request_time: float) -> None:
        """Record a successful request for monitoring statistics."""
        self._request_count += 1
        self._request_times.append(request_time)
        if len(self._request_times) > self._max_samples:
            self._request_times = self._request_times[-self._max_samples:]

    # ------------------------------------------------------------------
    # Per-domain locks
    # ------------------------------------------------------------------

    async def get_domain_lock(self, domain: str) -> asyncio.Lock:
        """Return a per-domain lock for protecting shared state."""
        async with self._domain_locks_lock:
            if domain not in self._domain_locks:
                self._domain_locks[domain] = asyncio.Lock()
            return self._domain_locks[domain]

    # ------------------------------------------------------------------
    # Monitoring stats
    # ------------------------------------------------------------------

    def get_monitoring_stats(self) -> dict:
        """Return rate monitoring statistics.

        Computes:
        - request_count: total successful requests made
        - request_rate_per_second: requests per second over the last 60 seconds
        - average_delay_seconds: average inter-request delay across samples
        - robots_blocked_count: number of URLs blocked by robots.txt
        """
        now = time.monotonic()
        recent = [
            t for t in self._request_times if now - t <= 60.0
        ]
        request_rate = len(recent) / 60.0 if recent else 0.0

        if self._delay_samples:
            average_delay = sum(self._delay_samples) / len(self._delay_samples)
        else:
            average_delay = 0.0

        return {
            "request_count": self._request_count,
            "request_rate_per_second": round(request_rate, 4),
            "average_delay_seconds": round(average_delay, 6),
            "robots_blocked_count": self._robots_blocked_count,
        }
