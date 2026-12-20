import asyncio
import random
import ssl
import time
from urllib.parse import urlparse

import aiohttp

from ..exceptions import (
    CircuitBreakerOpenError,
    CrawlerTimeoutError,
    HttpError,
    NetworkError,
    PermanentError,
    TransientError,
)
from ..logger import crawler_logger
from ..utilis import display_progress, display_summary
from .circuit_breaker import CircuitBreaker
from .crawler_queue import CrawlerQueue
from .html_parser import HTMLParser
from .rate_limiter import RateLimiter
from .retry_strategy import RetryStrategy
from .robots_parser import RobotsParser
from .semaphore_manager import SemaphoreManager

# ======================================
# Day 1: Basic Asynchronous HTTP Client
# ======================================

class AsyncCrawler:
    def __init__(
        self,
        max_concurrent: int = 10,
        requests_per_second: float | None = None,
        per_domain: bool = True,
        respect_robots: bool = False,
        user_agent: str = "*",
        user_agents: list[str] | None = None,
        rotate_user_agent: bool = False,
        min_delay: float = 0.0,
        jitter: float = 0.0,
        retry_strategy: RetryStrategy | None = None,
        circuit_breaker: CircuitBreaker | None = None,
    ):
        self.max_concurrent = max_concurrent
        self._session: aiohttp.ClientSession | None = None
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._timeout = aiohttp.ClientTimeout(
            connect=10,
            sock_read=10,
            total=30,
        )
        self._ssl_context = ssl.create_default_context()
        self._ssl_context.check_hostname = False
        self._ssl_context.verify_mode = ssl.CERT_NONE
        self._parser = HTMLParser()
        # State management (day 3)
        self.visited_urls: set[str] = set()
        self.failed_urls: dict[str, str] = {}
        self.processed_urls: dict[str, dict] = {}
        # Rate limiter (day 4)
        self._rate_limiter: RateLimiter | None = None
        if requests_per_second is not None:
            self._rate_limiter = RateLimiter(
                requests_per_second=requests_per_second,
                per_domain=per_domain,
            )
        # User-Agent (day 4)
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

        # Robots parser (day 4)
        self._respect_robots = respect_robots
        self._robots_parser: RobotsParser | None = None
        if respect_robots:
            self._robots_parser = RobotsParser(user_agent=user_agent)
        # Track last request time per domain for crawl-delay enforcement (day 4)
        self._last_request_time: dict[str, float] = {}
        # Per-domain locks to protect _last_request_time from concurrent access (day 4)
        self._domain_locks: dict[str, asyncio.Lock] = {}
        self._domain_locks_lock = asyncio.Lock()
        # Configurable delays (day 4)
        self.min_delay = min_delay
        self.jitter = jitter
        # Track error count per domain for exponential backoff (day 4)
        self._error_count: dict[str, int] = {}
        # Rate monitoring state (day 4)
        self._request_count = 0
        self._request_times: list[float] = []
        self._delay_samples: list[float] = []
        self._robots_blocked_count = 0
        self._max_samples = 1000  # cap to avoid unbounded growth
        # Retry strategy (day 5)
        self.retry_strategy: RetryStrategy | None = retry_strategy
        # Circuit breaker (day 5)
        self.circuit_breaker: CircuitBreaker | None = circuit_breaker

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(
                limit=self.max_concurrent,
                ssl=self._ssl_context,
            )
            self._session = aiohttp.ClientSession(
                timeout=self._timeout,
                connector=connector,
            )
        return self._session

    #add from day 4: Rate Limiting and Politeness Rules
    async def _get_user_agent(self) -> str:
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

    #add from day 4
    async def _get_domain_lock(self, domain: str) -> asyncio.Lock:
        """Return a per-domain lock for protecting _last_request_time access."""
        async with self._domain_locks_lock:
            if domain not in self._domain_locks:
                self._domain_locks[domain] = asyncio.Lock()
            return self._domain_locks[domain]

    async def fetch_url(self, url: str) -> str:
        async with self._semaphore:
            domain = urlparse(url).netloc
            user_agent = await self._get_user_agent()

            # Apply rate limit before making the request (day 4)
            if self._rate_limiter is not None:
                await self._rate_limiter.acquire(domain)

            # Check robots.txt before each request (day 4)
            if self._respect_robots and self._robots_parser is not None:
                base_url = f"{urlparse(url).scheme}://{domain}"
                try:
                    await self._robots_parser.fetch_robots(base_url)
                    if not self._robots_parser.can_fetch(url, user_agent):
                        crawler_logger.warning(f"Blocked by robots.txt: {url}")
                        self.failed_urls[url] = "Blocked by robots.txt"
                        self._robots_blocked_count += 1
                        raise PermissionError(f"Blocked by robots.txt: {url}")
                    # Apply crawl-delay from robots.txt
                    crawl_delay = self._robots_parser.get_crawl_delay_for_domain(domain)
                    if crawl_delay and crawl_delay > 0:
                        domain_lock = await self._get_domain_lock(domain)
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

            # Apply configurable delays: min_delay + jitter (day 4)
            if self.min_delay > 0 or self.jitter > 0:
                domain_lock = await self._get_domain_lock(domain)
                async with domain_lock:
                    now = time.monotonic()
                    last_time = self._last_request_time.get(domain, 0)
                    elapsed = now - last_time

                    # Calculate base delay: max of min_delay
                    # and any remaining crawl-delay
                    base_delay = self.min_delay
                    if self._respect_robots and self._robots_parser is not None:
                        crawl_delay = (
                            self._robots_parser
                            .get_crawl_delay_for_domain(domain)
                        )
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

            # Record inter-request delay for monitoring (day 4)
            domain_lock = await self._get_domain_lock(domain)
            async with domain_lock:
                now = time.monotonic()
                last_time = self._last_request_time.get(domain, 0)
                if last_time > 0:
                    delay = now - last_time
                    self._delay_samples.append(delay)
                    if len(self._delay_samples) > self._max_samples:
                        self._delay_samples = self._delay_samples[-self._max_samples:]
                self._last_request_time[domain] = now

            session = await self._get_session()
            crawler_logger.info(f"Starting download: {url} (User-Agent: {user_agent})")

            async def _fetch_once(url: str, **kwargs) -> str:
                """Perform a single HTTP request, converting low-level exceptions."""
                try:
                    async with session.get(
                        url,
                        headers={"User-Agent": user_agent},
                        **kwargs,
                    ) as response:
                        response.raise_for_status()
                        text = await response.text()
                        crawler_logger.info(f"Download completed: {url}")
                        # Reset error count on success
                        self._error_count[domain] = 0
                        # Record request for monitoring (day 4)
                        self._request_count += 1
                        self._request_times.append(now)
                        if len(self._request_times) > self._max_samples:
                            self._request_times = (
                                self._request_times[-self._max_samples:]
                            )
                        return text
                except aiohttp.ClientResponseError as exc:
                    # add from day 5: Error Handling and Automatic Retries
                    status = exc.status
                    crawler_logger.error(f"HTTP error for {url}: {status}")
                    if status in {429, 500, 503}:
                        raise TransientError(
                            f"HTTP {status} for {url}: {exc}"
                        ) from exc
                    if status in {401, 403, 404}:
                        raise PermanentError(
                            f"HTTP {status} for {url}: {exc}"
                        ) from exc
                    raise HttpError(f"HTTP error for {url}: {exc}") from exc
                except asyncio.TimeoutError as exc:
                    crawler_logger.error(f"Timeout for {url}: {type(exc).__name__}")
                    raise CrawlerTimeoutError(f"Timeout for {url}: {exc}") from exc
                except aiohttp.ClientError as exc:
                    crawler_logger.error(
                        f"Network error for {url}: {type(exc).__name__}"
                    )
                    raise NetworkError(f"Network error for {url}: {exc}") from exc

            async def _fetch_with_retry_timeout() -> str:
                """Execute _fetch_once with retry, increasing timeout on each attempt.

                Mirrors HttpClient.request(): on every retry after the first,
                the connect/read/total timeout is increased so slow responses
                get more time on subsequent attempts (mentor review, day 5,
                item 2).
                """
                attempt = 0
                base_connect = (
                    self._timeout.connect
                    if self._timeout.connect is not None
                    else 10
                )
                base_sock_read = (
                    self._timeout.sock_read
                    if self._timeout.sock_read is not None
                    else 10
                )
                base_total = (
                    self._timeout.total
                    if self._timeout.total is not None
                    else 30
                )

                async def _attempt() -> str:
                    nonlocal attempt
                    call_kwargs: dict = {}
                    if attempt > 0:
                        # Increase timeout on each retry to allow slow
                        # responses more time to complete on subsequent
                        # attempts.
                        call_kwargs["timeout"] = aiohttp.ClientTimeout(
                            connect=base_connect + (attempt * 10),
                            sock_read=base_sock_read + (attempt * 10),
                            total=base_total + (attempt * 30),
                        )
                    attempt += 1
                    return await _fetch_once(url, **call_kwargs)

                if self.retry_strategy is None:
                    # Should not happen: _fetch_with_retry_timeout is only
                    # called from _execute_fetch when retry_strategy is set.
                    raise RuntimeError("retry_strategy must be set")
                return await self.retry_strategy.execute_with_retry(_attempt)

            async def _execute_fetch() -> str:
                """Execute the fetch, applying retry strategy if configured."""
                if self.retry_strategy is not None:
                    # Automatic retries when fetching fails (day 5)
                    return await _fetch_with_retry_timeout()
                return await _fetch_once(url)

            try:
                if self.circuit_breaker is not None:
                    # Circuit breaker blocks domains with high error rates (day 5)
                    return await self.circuit_breaker.call(domain, _execute_fetch)
                return await _execute_fetch()
            except (HttpError, CrawlerTimeoutError, NetworkError):
                self._error_count[domain] = self._error_count.get(domain, 0) + 1
                raise
            except CircuitBreakerOpenError:
                # Domain blocked by circuit breaker; do not increment the
                # legacy per-domain error counter.
                raise

    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        tasks = [self.fetch_url(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {
            url: result
            for url, result in zip(urls, results, strict=False)
            if not isinstance(result, BaseException)
        }

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    # add from day 4
    def get_monitoring_stats(self) -> dict:
        """Return rate monitoring statistics (day 4).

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
        } | (self.retry_strategy.stats.snapshot() if self.retry_strategy else {})

    # add from day 2: HTML Parsing and Data Extraction
    async def fetch_and_parse(self, url: str) -> dict:
        html = await self.fetch_url(url)
        parsed = await self._parser.parse_html(html, url)
        return {
            "url": url,
            "title": parsed["metadata"]["title"],
            "text": parsed["text"],
            "links": parsed["links"],
            "metadata": parsed["metadata"],
        }

    # add from day 3: Managing Concurrency and Queues
    async def crawl(
        self,
        start_urls: list[str],
        max_pages: int = 100,
        max_depth: int = 3,
        same_domain_only: bool = False,
        exclude_patterns: list[str] | None = None,
        include_patterns: list[str] | None = None,
        respect_robots: bool = False,   #add from day 4
    ) -> list[dict]:
        if max_pages <= 0:
            # No result slot can ever be reserved (mentor review, day 5)
            crawler_logger.warning(
                f"crawl() called with max_pages={max_pages}; nothing to crawl"
            )
            return []

        queue = CrawlerQueue()
        for url in start_urls:
            queue.add_url(url, priority=0, depth=0)

        results: list[dict] = []
        start_domain = urlparse(start_urls[0]).netloc if start_urls else ""
        start_time = time.time()
        processed = 0
        # max_pages slot accounting (mentor review, day 5, item 1):
        # `reserved` counts the slots taken by in-flight workers, so that
        # checking "is a slot available" and taking it is one atomic
        # operation guarded by results_lock. A plain max_pages_reached
        # check can be passed by several workers simultaneously, after
        # which each appends a result and the limit is exceeded.
        reserved = 0
        results_lock = asyncio.Lock()
        # Workers wait on this condition (bound to results_lock) until a
        # slot is free, the limit is reached, or the crawl is stopping
        slot_condition = asyncio.Condition(results_lock)
        max_pages_reached = asyncio.Event()
        # Set when the crawl shuts down so slot waiters wake up and exit
        crawl_stopping = asyncio.Event()

        semaphore_manager = SemaphoreManager(
            global_limit=self.max_concurrent,
            per_domain_limit=max(1, self.max_concurrent // 2),
        )

        # Initialize robots parser if respect_robots is enabled (day 4)
        if respect_robots and self._robots_parser is None:
            self._robots_parser = RobotsParser()
            self._respect_robots = True

        # Track last request time per domain for crawl-delay enforcement (day 4)
        last_request_time: dict[str, float] = {}
        # Per-domain locks for local last_request_time in crawl()
        crawl_domain_locks: dict[str, asyncio.Lock] = {}
        crawl_domain_locks_lock = asyncio.Lock()

        async def _get_crawl_domain_lock(domain: str) -> asyncio.Lock:
            async with crawl_domain_locks_lock:
                if domain not in crawl_domain_locks:
                    crawl_domain_locks[domain] = asyncio.Lock()
                return crawl_domain_locks[domain]

        async def _release_reserved_slot() -> None:
            """Return a reserved max_pages slot and wake waiting workers."""
            nonlocal reserved
            async with slot_condition:
                reserved -= 1
                slot_condition.notify_all()

        def _slot_available() -> bool:
            """Вернуть True, если есть свободный слот max_pages для нового воркера."""
            return (
                crawl_stopping.is_set()
                or max_pages_reached.is_set()
                or processed + reserved < max_pages
            )

        async def worker() -> None:
            nonlocal processed, reserved
            while True:
                url = await queue.get_next()
                if url is None:
                    break
                # Fast path: stop when the limit is reached or crawl ends
                if max_pages_reached.is_set() or crawl_stopping.is_set():
                    queue.task_done()
                    continue
                # Atomically reserve one of the remaining max_pages slots
                # BEFORE processing the URL (mentor review, day 5, item 1)
                async with slot_condition:
                    await slot_condition.wait_for(_slot_available)
                    if (
                        crawl_stopping.is_set()
                        or max_pages_reached.is_set()
                    ):
                        queue.task_done()
                        continue
                    reserved += 1
                depth = queue.get_url_depth(url)
                domain = urlparse(url).netloc
                await semaphore_manager.acquire(domain)
                try:
                    if url in self.visited_urls:
                        # No result will be produced: give the slot back
                        await _release_reserved_slot()
                        continue
                    # Check robots.txt before crawling (day 4)
                    if self._respect_robots and self._robots_parser is not None:
                        try:
                            base_url = f"{urlparse(url).scheme}://{domain}"
                            await self._robots_parser.fetch_robots(base_url)
                            if not self._robots_parser.can_fetch(url, self.user_agent):
                                crawler_logger.warning(
                                    f"Blocked by robots.txt: {url}"
                                )
                                self.failed_urls[url] = "Blocked by robots.txt"
                                self._robots_blocked_count += 1
                                queue.mark_failed(url, "Blocked by robots.txt")
                                # No result will be produced: give the slot back
                                await _release_reserved_slot()
                                continue
                            # Apply crawl-delay from robots.txt
                            crawl_delay = (
                                self._robots_parser
                                .get_crawl_delay_for_domain(domain)
                            )
                            if crawl_delay and crawl_delay > 0:
                                domain_lock = await _get_crawl_domain_lock(domain)
                                async with domain_lock:
                                    now = time.monotonic()
                                    last_time = last_request_time.get(domain, 0)
                                    elapsed = now - last_time
                                    if elapsed < crawl_delay:
                                        await asyncio.sleep(crawl_delay - elapsed)
                                    last_request_time[domain] = time.monotonic()
                        except Exception as exc:
                            # If robots.txt cannot be fetched, allow crawling
                            crawler_logger.warning(
                                f"Could not fetch robots.txt for {domain}: {exc}"
                            )
                    self.visited_urls.add(url)
                    try:
                        parsed = await self.fetch_and_parse(url)
                        async with results_lock:
                            self.processed_urls[url] = parsed
                            results.append(parsed)
                            processed += 1
                            # The reserved slot became a collected result
                            reserved -= 1
                            # Check if max_pages limit is reached
                            if processed >= max_pages:
                                max_pages_reached.set()
                                # Wake workers waiting for a slot:
                                # the limit is now full
                                slot_condition.notify_all()
                            # Display progress in real time
                            display_progress(
                                processed=processed,
                                queue_size=queue.get_stats()["queued"],
                                error_count=len(self.failed_urls),
                                start_time=start_time,
                            )
                        if depth < max_depth and not max_pages_reached.is_set():
                            for link in parsed["links"]:
                                if (
                                    link not in self.visited_urls
                                    and self._url_allowed(
                                        link,
                                        start_domain,
                                        same_domain_only,
                                        exclude_patterns,
                                        include_patterns,
                                    )
                                ):
                                    queue.add_url(link,
                                                  priority=depth + 1,
                                                  depth=depth + 1
                                                  )
                    except Exception as exc:
                        self.failed_urls[url] = str(exc)
                        crawler_logger.error(f"Failed to crawl: {url}")
                        queue.mark_failed(url, str(exc))
                        # The failed URL produced no result: give its
                        # reserved slot back so another URL can be crawled
                        await _release_reserved_slot()
                        display_progress(
                            processed=processed,
                            queue_size=queue.get_stats()["queued"],
                            error_count=len(self.failed_urls),
                            start_time=start_time,
                        )
                finally:
                    semaphore_manager.release(domain)
                    queue.task_done()

        workers = [
            asyncio.create_task(worker()) for _ in range(self.max_concurrent)
        ]

        # Wait until max_pages reached or all tasks are done
        while len(results) < max_pages:
            try:
                await asyncio.wait_for(queue.join(), timeout=0.1)
                break
            except asyncio.TimeoutError:
                continue

        # Stop workers waiting for a max_pages slot, then stop the rest
        crawl_stopping.set()
        async with slot_condition:
            slot_condition.notify_all()

        # Signal workers to stop and wait for them
        queue.close()
        await asyncio.gather(*workers, return_exceptions=True)

        # Display summary for the crawl session
        display_summary(
            processed=processed,
            start_time=start_time,
        )
        return results

    # add from day 3
    def _url_allowed(
        self,
        url: str,
        start_domain: str,
        same_domain_only: bool,
        exclude_patterns: list[str] | None,
        include_patterns: list[str] | None,
    ) -> bool:
        if same_domain_only:
            domain = urlparse(url).netloc
            if domain != start_domain:
                return False
        if exclude_patterns:
            for pattern in exclude_patterns:
                if pattern in url:
                    return False
        if include_patterns:
            matched = any(pattern in url for pattern in include_patterns)
            if not matched:
                return False
        return True
