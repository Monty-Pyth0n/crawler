import asyncio

import aiohttp


class AsyncCrawler:
    def __init__(self, max_concurrent: int = 10):
        self.max_concurrent = max_concurrent
        self._session: aiohttp.ClientSession | None = None
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def fetch_url(self, url: str) -> str:
        async with self._semaphore:
            session = await self._get_session()
            async with session.get(url) as response:
                return await response.text()

    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        tasks = [self.fetch_url(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {
            url: result
            for url, result in zip(urls, results)
            if not isinstance(result, BaseException)
        }

    async def close(self):
        if self._session is not None and not self._session.closed:
            await self._session.close()
