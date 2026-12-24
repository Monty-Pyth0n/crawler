import asyncio
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

if TYPE_CHECKING:
    from ..crawler import AsyncCrawler

from ..logger import crawler_logger, error_logger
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
    ) -> list[dict[str, Any]]:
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

        results: list[dict[str, Any]] = []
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

        def _slot_available() -> bool:
            return (
                crawl_stopping.is_set()
                or max_pages_reached.is_set()
                or processed + reserved < max_pages
            )

        async def _reserve_slot() -> bool:
            """Reserve a slot for a result if available,
            or return False if the crawl is stopping or max_pages reached."""
            nonlocal reserved

            async with slot_condition:
                await slot_condition.wait_for(_slot_available)

                if crawl_stopping.is_set() or max_pages_reached.is_set():
                    return False

                reserved += 1
                return True

        async def _release_reserved_slot() -> None:
            """Release a reserved slot when a URL fails to produce a result."""
            nonlocal reserved
            async with slot_condition:
                reserved -= 1
                slot_condition.notify_all()


        def _log_progress() -> None:
            """Log the current progress of the crawl."""
            display_progress(
                processed=processed,
                queue_size=queue.get_stats()["queued"],
                error_count=len(self._crawler.failed_urls),
                start_time=start_time,
            )

        async def _process_url(url: str, depth: int) -> None:
            """Process a single URL: fetch, parse, and enqueue links."""
            nonlocal processed, reserved

            if url in self._crawler.visited_urls:
                return

            self._crawler.visited_urls.add(url)

            try:
                parsed = await self._crawler.fetch_and_parse(url)

            except Exception as exc:
                self._crawler.failed_urls[url] = str(exc)
                crawler_logger.error(f"Failed to crawl: {url}")
                queue.mark_failed(url, str(exc))
                _log_progress()
                raise

            async with results_lock:
                self._crawler.processed_urls[url] = parsed
                results.append(parsed)
                processed += 1
                reserved -= 1

                if processed >= max_pages:
                    max_pages_reached.set()
                    slot_condition.notify_all()
                _log_progress()

            # Save to storage (day 6) — errors must not break the crawl
            if self._crawler.storage is not None:
                try:
                    await self._crawler.storage.save(parsed)
                except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
                    error_logger.error(
                        "Storage save failed for %s: %s", url, exc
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

        async def worker() -> None:
            """Worker task that processes URLs from the queue."""
            nonlocal processed, reserved
            while True:
                url = await queue.get_next()

                if url is None:
                    break

                reserved_slot = False
                semaphore_acquired = False
                domain = urlparse(url).netloc

                try:
                    if max_pages_reached.is_set() or crawl_stopping.is_set():
                        continue

                    # Reserve a slot before processing the URL (day 5)
                    if not await _reserve_slot():
                        continue

                    reserved_slot = True

                    await semaphore_manager.acquire(domain)
                    semaphore_acquired = True

                    depth = queue.get_url_depth(url)

                    try:
                        await _process_url(url, depth)
                    except Exception:
                        # Release the reserved slot and
                        # continue to the next URL instead of killing the
                        # worker (fixes the "error stops the crawl" bug).
                        pass
                    else:
                        # Successful processing consumes the reserved slot.
                        reserved_slot = False

                finally:
                    if semaphore_acquired:
                        semaphore_manager.release(domain)

                    if reserved_slot:
                        await _release_reserved_slot()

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
