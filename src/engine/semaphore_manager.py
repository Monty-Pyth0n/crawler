import asyncio

# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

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
