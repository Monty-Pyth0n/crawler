import asyncio
import time
from typing import TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from ..crawler import AsyncCrawler

from ..logger import crawler_logger
from ..utilis import display_progress, display_summary, url_allowed
from .crawler_queue import CrawlerQueue
from .semaphore_manager import SemaphoreManager

# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

class CrawlEngine:
    """Executes the crawl loop, decoupled from AsyncCrawler.

    Holds all state and logic needed to run a breadth-first crawl with
    depth limits, concurrency control, politeness rules and max_pages
    slot reservation. AsyncCrawler only delegates to this engine.
    """

    def __init__(self, crawler: "AsyncCrawler") -> None:
        self._crawler = crawler

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        start_urls: list[str],
        max_pages: int = 100,
        max_depth: int = 3,
        same_domain_only: bool = False,
        exclude_patterns: list[str] | None = None,
        include_patterns: list[str] | None = None,
        respect_robots: bool = False,
    ) -> list[dict]:
        """Run the crawl loop and return collected results."""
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
            global_limit=self._crawler.max_concurrent,
            per_domain_limit=max(1, self._crawler.max_concurrent // 2),
        )

        # Initialize robots parser if respect_robots is enabled (day 4)
        if respect_robots and self._crawler.politeness.robots_parser is None:
            from ..politeness.robots_parser import RobotsParser

            self._crawler.politeness.robots_parser = RobotsParser()
            self._crawler.politeness.respect_robots = True

        async def _release_reserved_slot() -> None:
            nonlocal reserved
            async with slot_condition:
                reserved -= 1
                slot_condition.notify_all()

        def _slot_available() -> bool:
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
                    if url in self._crawler.visited_urls:
                        # No result will be produced: give the slot back
                        await _release_reserved_slot()
                        continue
                    self._crawler.visited_urls.add(url)
                    try:
                        parsed = await self._crawler.fetch_and_parse(url)
                        async with results_lock:
                            self._crawler.processed_urls[url] = parsed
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
                                error_count=len(self._crawler.failed_urls),
                                start_time=start_time,
                            )
                        if depth < max_depth and not max_pages_reached.is_set():
                            for link in parsed["links"]:
                                if (
                                    link not in self._crawler.visited_urls
                                    and url_allowed(
                                        link,
                                        start_domain,
                                        same_domain_only,
                                        exclude_patterns,
                                        include_patterns,
                                    )
                                ):
                                    queue.add_url(
                                        link,
                                        priority=depth + 1,
                                        depth=depth + 1,
                                    )
                    except Exception as exc:
                        self._crawler.failed_urls[url] = str(exc)
                        crawler_logger.error(f"Failed to crawl: {url}")
                        queue.mark_failed(url, str(exc))
                        # The failed URL produced no result: give its
                        # reserved slot back so another URL can be crawled
                        await _release_reserved_slot()
                        display_progress(
                            processed=processed,
                            queue_size=queue.get_stats()["queued"],
                            error_count=len(self._crawler.failed_urls),
                            start_time=start_time,
                        )
                finally:
                    semaphore_manager.release(domain)
                    queue.task_done()

        workers = [
            asyncio.create_task(worker())
            for _ in range(self._crawler.max_concurrent)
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
