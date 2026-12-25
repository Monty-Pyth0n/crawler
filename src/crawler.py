import asyncio
import inspect
import ssl
from datetime import datetime, timezone
from typing import Any, Literal, overload
from urllib.parse import urlparse

from .engine.crawl_engine import CrawlEngine
from .exceptions import (
    CircuitBreakerOpenError,
    CrawlerTimeoutError,
    HttpError,
    NetworkError,
)
from .http.circuit_breaker import CircuitBreaker
from .http.http_client import HttpClient
from .http.retry_strategy import RetryStrategy
from .logger import crawler_logger
from .parsing.html_parser import HTMLParser
from .politeness.politeness_manager import PolitenessManager
from .politeness.rate_limiter import RateLimiter
from .politeness.robots_parser import RobotsParser
from .storage.data_storage import DataStorage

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
        storage: DataStorage | None = None,
    ):
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        _ssl_context = ssl.create_default_context()
        _ssl_context.check_hostname = False
        _ssl_context.verify_mode = ssl.CERT_NONE
        self.http_client = HttpClient(
            ssl_context=_ssl_context,
            connector_limit=self.max_concurrent,
            retry_strategy=retry_strategy,
        )
        # HTML parsing (day 2)
        self._parser = HTMLParser()
        # State management (day 3)
        self.visited_urls: set[str] = set()
        self.failed_urls: dict[str, str] = {}
        self.processed_urls: dict[str, dict[str, Any]] = {}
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
        # Retry strategy and Circuit breaker (day 5)
        self.retry_strategy: RetryStrategy | None = retry_strategy
        self.circuit_breaker: CircuitBreaker | None = circuit_breaker
        # Storage (day 6)
        self.storage: DataStorage | None = storage


    # Overloads were added so that the linter doesn’t complain
    # in the `fetch_urls` function about fetch_url (day 6)
    @overload
    async def fetch_url(
        self, url: str, *, with_info: Literal[False] = False
    ) -> str:
        pass

    @overload
    async def fetch_url(
        self, url: str, *, with_info: Literal[True]
    ) -> tuple[str, int, str]:
        pass

    async def fetch_url(
        self,
        url: str,
        with_info: bool = False, # result format (day 6)
    ) -> str | tuple[str, int, str]:
        """Fetch a single URL and return `html` or `(html, status_code, content_type)`.

        Applies politeness rules and circuit breaker if configured.
        """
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

            async def request() -> str | tuple[str, int, str]:
                """Perform a HTTP request via HttpClient."""
                return await self.http_client.get(
                    url,
                    headers={"User-Agent": user_agent},
                    with_info=with_info,
                )

            try:
                if self.circuit_breaker is not None:
                    # Circuit breaker blocks domains with high error rates (day 5)
                    result = await self.circuit_breaker.call(
                        domain,
                        request,
                    )
                else:
                    crawler_logger.info(f"Download completed: {url}")
                    # Reset error count on success
                    self.politeness.reset_error_count(domain)
                    # Record request for monitoring (day 4)
                    self.politeness.record_request(request_time)

                    result = await request()

                return result if with_info else result[0]

            except (HttpError, CrawlerTimeoutError, NetworkError):
                self.politeness.increment_error_count(domain)
                raise
            except CircuitBreakerOpenError:
                # Domain blocked by circuit breaker; do not increment the
                # legacy per-domain error counter.
                raise


    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        """Fetch multiple URLs in parallel, returning a dict of results."""
        tasks = [self.fetch_url(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {
            url: result
            for url, result in zip(urls, results, strict=False)
            if not isinstance(result, BaseException)
        }


    async def close(self) -> None:
        """Close the crawler and its resources."""
        await self.http_client.close()
        if self.storage is not None:
            await self.storage.close()
        if self.politeness.robots_parser is not None:
            close_method = getattr(
                self.politeness.robots_parser, "close", None
            )
            if close_method is not None and inspect.iscoroutinefunction(
                close_method
            ):
                await self.politeness.robots_parser.close()


    # add from day 2: HTML Parsing and Data Extraction
    async def fetch_and_parse(self, url: str) -> dict[str, Any]:
        """Fetch a URL and parse its HTML content, returning structured data.

        Includes the mandatory day-6 fields: ``crawled_at``, ``status_code``
        and ``content_type``.
        """
        html, status_code, content_type = await self.fetch_url(url, with_info=True)
        parsed = await self._parser.parse_html(html, url)
        return {
            "url": url,
            "title": parsed["metadata"]["title"],
            "text": parsed["text"],
            "links": parsed["links"],
            "metadata": parsed["metadata"],
            "crawled_at": datetime.now(timezone.utc),
            "status_code": status_code,
            "content_type": content_type,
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
        respect_robots: bool = False,
    ) -> list[dict[str, Any]]:
        """Crawl the web starting from the given URLs.
                Return: a list of parsed results
        """

        engine = CrawlEngine(self)
        return await engine.run(
            start_urls,
            max_pages=max_pages,
            max_depth=max_depth,
            same_domain_only=same_domain_only,
            exclude_patterns=exclude_patterns,
            include_patterns=include_patterns,
            respect_robots=respect_robots,
        )

    # add from day 4: Rate Limiting and Politeness Rules
    def get_monitoring_stats(self) -> dict[str, Any]:
        """Return rate monitoring statistics."""
        return self.politeness.get_monitoring_stats() | (
            self.retry_strategy.stats.snapshot() if self.retry_strategy else {}
        )
