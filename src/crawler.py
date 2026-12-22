import asyncio
import inspect
import ssl
import time
from urllib.parse import urlparse

import aiohttp

from .engine.crawler_queue import CrawlerQueue
from .engine.semaphore_manager import SemaphoreManager
from .exceptions import (
    CircuitBreakerOpenError,
    CrawlerTimeoutError,
    HttpError,
    NetworkError,
    PermanentError,
    TransientError,
)
from .http.circuit_breaker import CircuitBreaker
from .http.http_client import HttpClient
from .http.retry_strategy import RetryStrategy
from .logger import crawler_logger
from .parsing.html_parser import HTMLParser
from .politeness.politeness_manager import PolitenessManager
from .politeness.rate_limiter import RateLimiter
from .politeness.robots_parser import RobotsParser
from .utilis import (
    display_progress,
    display_summary,
    url_allowed,
)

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
        self._semaphore = asyncio.Semaphore(max_concurrent)
        _ssl_context = ssl.create_default_context()
        _ssl_context.check_hostname = False
        _ssl_context.verify_mode = ssl.CERT_NONE
        self.http_client = HttpClient(
            ssl_context=_ssl_context,
            connector_limit=self.max_concurrent,
        )
        self._parser = HTMLParser()
        # State management (day 3)
        self.visited_urls: set[str] = set()
        self.failed_urls: dict[str, str] = {}
        self.processed_urls: dict[str, dict] = {}
        # Politeness manager (day 4)
        self.politeness = PolitenessManager(
            user_agent=user_agent,
            user_agents=user_agents,
            rotate_user_agent=rotate_user_agent,
            min_delay=min_delay,
            jitter=jitter,
            respect_robots=respect_robots,
        )
        if requests_per_second is not None:
            self.politeness.rate_limiter = RateLimiter(
                requests_per_second=requests_per_second,
                per_domain=per_domain,
            )
        if respect_robots:
            self.politeness.robots_parser = RobotsParser(user_agent=user_agent)
        # Retry strategy (day 5)
        self.retry_strategy: RetryStrategy | None = retry_strategy
        # Circuit breaker (day 5)
        self.circuit_breaker: CircuitBreaker | None = circuit_breaker

    async def fetch_url(self, url: str) -> str:
        async with self._semaphore:
            domain = urlparse(url).netloc
            user_agent = await self.politeness.get_user_agent()

            # Apply rate limit before making the request (day 4)
            await self.politeness.acquire_rate_limit(domain)

            # Check robots.txt before each request (day 4)
            base_url = f"{urlparse(url).scheme}://{domain}"
            try:
                await self.politeness.check_robots_and_apply_crawl_delay(
                    url, user_agent, domain, base_url
                )
            except PermissionError:
                self.failed_urls[url] = "Blocked by robots.txt"
                raise

            # Apply configurable delays: min_delay + jitter (day 4)
            await self.politeness.apply_delays(domain)

            # Record inter-request delay for monitoring (day 4)
            request_time = await self.politeness.record_timing(domain)

            crawler_logger.info(f"Starting download: {url} (User-Agent: {user_agent})")

            async def _fetch_once(url: str, **kwargs) -> str:
                """
                Perform a single HTTP request via HttpClient,
                converting low-level exceptions.
                """
                text = await self.http_client.get(
                    url,
                    headers={"User-Agent": user_agent},
                    **kwargs,
                )
                crawler_logger.info(f"Download completed: {url}")
                # Reset error count on success
                self.politeness.reset_error_count(domain)
                # Record request for monitoring (day 4)
                self.politeness.record_request(request_time)
                return text

            async def _fetch_with_retry_timeout() -> str:
                """Execute _fetch_once with retry, increasing timeout on each attempt.

                Mirrors HttpClient.request(): on every retry after the first,
                the connect/read/total timeout is increased so slow responses
                get more time on subsequent attempts.
                """
                attempt = 0
                base_connect = (
                    self.http_client._timeout.connect
                    if self.http_client._timeout.connect is not None
                    else 10
                )
                base_sock_read = (
                    self.http_client._timeout.sock_read
                    if self.http_client._timeout.sock_read is not None
                    else 10
                )
                base_total = (
                    self.http_client._timeout.total
                    if self.http_client._timeout.total is not None
                    else 30
                )

                async def _attempt(url: str) -> str:
                    nonlocal attempt
                    call_kwargs: dict = {}
                    if attempt > 0:
                        # Increase timeout on each retry to allow slow
                        # responses more time to complete on subsequent
                        # attempts
                        call_kwargs["timeout"] = aiohttp.ClientTimeout(
                            connect=base_connect + (attempt * 10),
                            sock_read=base_sock_read + (attempt * 10),
                            total=base_total + (attempt * 30),
                        )
                    attempt += 1
                    return await _fetch_once(url, **call_kwargs)

                if self.retry_strategy is None:
                    # Should not happen: _fetch_with_retry_timeout is only
                    # called from _execute_fetch when retry_strategy is set
                    raise RuntimeError("retry_strategy must be set")
                # We pass the URL explicitly so that RetryStrategy can extract it
                # from args and write it to permanent_error_urls (day 5)
                return await self.retry_strategy.execute_with_retry(_attempt, url)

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
                self.politeness.increment_error_count(domain)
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
        await self.http_client.close()
        if self.politeness.robots_parser is not None:
            close_method = getattr(
                self.politeness.robots_parser, "close", None
            )
            if close_method is not None and inspect.iscoroutinefunction(
                close_method
            ):
                await self.politeness.robots_parser.close()

    # add from day 4
    def get_monitoring_stats(self) -> dict:
        """Return rate monitoring statistics (day 4).

        Computes:
        - request_count: total successful requests made
        - request_rate_per_second: requests per second over the last 60 seconds
        - average_delay_seconds: average inter-request delay across samples
        - robots_blocked_count: number of URLs blocked by robots.txt
        """
        return self.politeness.get_monitoring_stats() | (
            self.retry_strategy.stats.snapshot() if self.retry_strategy else {}
        )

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
            # No result slot can ever be reserved (day 5)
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
        if respect_robots and self.politeness.robots_parser is None:
            self.politeness.robots_parser = RobotsParser()
            self.politeness.respect_robots = True

        # # Track last request time per domain for crawl-delay enforcement (day 4)
        # last_request_time: dict[str, float] = {}
        # # Per-domain locks for local last_request_time in crawl()
        # crawl_domain_locks: dict[str, asyncio.Lock] = {}
        # crawl_domain_locks_lock = asyncio.Lock()

        # async def _get_crawl_domain_lock(domain: str) -> asyncio.Lock:
        #     async with crawl_domain_locks_lock:
        #         if domain not in crawl_domain_locks:
        #             crawl_domain_locks[domain] = asyncio.Lock()
        #         return crawl_domain_locks[domain]

        async def _release_reserved_slot() -> None:
            """Return a reserved max_pages slot and wake waiting workers."""
            nonlocal reserved
            async with slot_condition:
                reserved -= 1
                slot_condition.notify_all()

        def _slot_available() -> bool:
            """Return True if a `max_pages` slot is available for reservation."""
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
                # BEFORE processing the URL (day 5)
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
                    if (
                        self.politeness.respect_robots
                        and self.politeness.robots_parser is not None
                    ):

                        try:
                            base_url = f"{urlparse(url).scheme}://{domain}"
                            user_agent = await self.politeness.get_user_agent()
                            await self.politeness.check_robots_and_apply_crawl_delay(
                                url, user_agent, domain, base_url
                            )
                        except PermissionError:
                            self.failed_urls[url] = "Blocked by robots.txt"
                            queue.mark_failed(url, "Blocked by robots.txt")
                            # No result will be produced: give the slot back
                            await _release_reserved_slot()
                            continue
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
                                    and url_allowed(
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

