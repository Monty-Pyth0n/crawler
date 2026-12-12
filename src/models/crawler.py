import asyncio
import heapq
import ssl
import time
from urllib.parse import urlparse

import aiohttp

from ..exceptions import CrawlerTimeoutError, HttpError, NetworkError
from ..logger import crawler_logger
from ..utilis import display_progress, display_summary
from .html_parser import HTMLParser

# ======================================
# Day 1: Basic Asynchronous HTTP Client
# ======================================

class AsyncCrawler:
    def __init__(self, max_concurrent: int = 10):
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

    async def fetch_url(self, url: str) -> str:
        async with self._semaphore:
            session = await self._get_session()
            crawler_logger.info(f"Starting download: {url}")
            try:
                async with session.get(url) as response:
                    response.raise_for_status()
                    text = await response.text()
                    crawler_logger.info(f"Download completed: {url}")
                    return text
            except aiohttp.ClientResponseError as exc:
                crawler_logger.error(f"HTTP error for {url}: {type(exc).__name__}")
                raise HttpError(f"HTTP error for {url}: {exc}") from exc
            except asyncio.TimeoutError as exc:
                crawler_logger.error(f"Timeout for {url}: {type(exc).__name__}")
                raise CrawlerTimeoutError(f"Timeout for {url}: {exc}") from exc
            except aiohttp.ClientError as exc:
                crawler_logger.error(f"Network error for {url}: {type(exc).__name__}")
                raise NetworkError(f"Network error for {url}: {exc}") from exc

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
    ) -> list[dict]:
        queue: list[tuple[str, int]] = [(url, 0) for url in start_urls]
        results: list[dict] = []
        start_domain = urlparse(start_urls[0]).netloc if start_urls else ""
        start_time = time.time()
        processed = 0

        while queue and len(results) < max_pages:
            url, depth = queue.pop(0)
            if url in self.visited_urls or depth > max_depth:
                continue
            if not self._url_allowed(
                url, start_domain, same_domain_only, exclude_patterns, include_patterns
            ):
                continue
            self.visited_urls.add(url)
            try:
                parsed = await self.fetch_and_parse(url)
                self.processed_urls[url] = parsed
                results.append(parsed)
                processed += 1
                # Display progress in real time
                display_progress(
                    processed=processed,
                    queue_size=len(queue),
                    error_count=len(self.failed_urls),
                    start_time=start_time,
                )
                for link in parsed["links"]:
                    if link not in self.visited_urls and self._url_allowed(
                        link, start_domain,
                        same_domain_only,
                        exclude_patterns, include_patterns
                    ):
                        queue.append((link, depth + 1))
            except Exception as exc:
                self.failed_urls[url] = str(exc)
                crawler_logger.error(f"Failed to crawl: {url}")
                display_progress(
                    processed=processed,
                    queue_size=len(queue),
                    error_count=len(self.failed_urls),
                    start_time=start_time,
                )
                continue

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

# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

class CrawlerQueue:
    def __init__(self) -> None:
        self._heap: list[tuple[int, int, str]] = []
        self._counter = 0
        self._lock = asyncio.Lock()
        self._event = asyncio.Event()
        self._processed: set[str] = set()
        self._failed: dict[str, str] = {}
        self._in_queue: set[str] = set()

    def add_url(self, url: str, priority: int = 0) -> None:
        if url in self._in_queue or url in self._processed:
            return
        self._counter += 1
        heapq.heappush(self._heap, (priority, self._counter, url))
        self._in_queue.add(url)
        self._event.set()

    async def get_next(self) -> str | None:
        while True:
            async with self._lock:
                if self._heap:
                    _, _, url = heapq.heappop(self._heap)
                    self._in_queue.discard(url)
                    return url
                self._event.clear()
            await self._event.wait()

    def mark_processed(self, url: str) -> None:
        self._processed.add(url)

    def mark_failed(self, url: str, error: str) -> None:
        self._failed[url] = error

    def get_stats(self) -> dict:
        return {
            "queued": len(self._heap),
            "processed": len(self._processed),
            "failed": len(self._failed),
        }


class SemaphoreManager:
    def __init__(self, global_limit: int = 10, per_domain_limit: int = 2) -> None:
        self._global_semaphore = asyncio.Semaphore(global_limit)
        self._per_domain_limit = per_domain_limit
        self._domain_semaphores: dict[str, asyncio.Semaphore] = {}
        self._lock = asyncio.Lock()
        self._active_tasks = 0

    def _get_domain_semaphore(self, domain: str) -> asyncio.Semaphore:
        if domain not in self._domain_semaphores:
            self._domain_semaphores[domain] = asyncio.Semaphore(self._per_domain_limit)
        return self._domain_semaphores[domain]

    async def acquire(self, domain: str) -> None:
        await self._global_semaphore.acquire()
        domain_semaphore = self._get_domain_semaphore(domain)
        await domain_semaphore.acquire()
        self._active_tasks += 1

    def release(self, domain: str) -> None:
        self._global_semaphore.release()
        domain_semaphore = self._get_domain_semaphore(domain)
        domain_semaphore.release()
        self._active_tasks -= 1

    def get_active_count(self) -> int:
        return self._active_tasks
