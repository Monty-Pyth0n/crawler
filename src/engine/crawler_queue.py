import asyncio
import heapq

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
        self._url_depths: dict[str, int] = {}
        self._closed = False
        self._unfinished_tasks = 0
        self._all_done = asyncio.Event()
        self._all_done.set()

    def close(self) -> None:
        self._closed = True
        self._event.set()
        if self._unfinished_tasks == 0:
            self._all_done.set()

    def task_done(self) -> None:
        """Mark one previously retrieved task as done."""
        if self._unfinished_tasks > 0:
            self._unfinished_tasks -= 1
        if self._unfinished_tasks == 0:
            self._all_done.set()

    async def join(self) -> None:
        """Block until all items in the queue have been processed."""
        await self._all_done.wait()

    def add_url(self, url: str, priority: int = 0, depth: int = 0) -> None:
        if url in self._in_queue or url in self._processed:
            return
        self._counter += 1
        heapq.heappush(self._heap, (priority, self._counter, url))
        self._in_queue.add(url)
        self._url_depths[url] = depth
        self._unfinished_tasks += 1
        self._all_done.clear()
        self._event.set()

    def get_url_depth(self, url: str) -> int:
        return self._url_depths.get(url, 0)

    async def get_next(self) -> str | None:
        while True:
            async with self._lock:
                if self._heap:
                    _, _, url = heapq.heappop(self._heap)
                    self._in_queue.discard(url)
                    return url
                if self._closed:
                    return None
                self._event.clear()
            await self._event.wait()

    def mark_processed(self, url: str) -> None:
        self._processed.add(url)

    def mark_failed(self, url: str, error: str) -> None:
        self._failed[url] = error

    def get_stats(self) -> dict[str, int]:
        return {
            "queued": len(self._heap),
            "processed": len(self._processed),
            "failed": len(self._failed),
        }
