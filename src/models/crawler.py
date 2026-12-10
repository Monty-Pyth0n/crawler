import asyncio
import ssl

import aiohttp

from ..exceptions import CrawlerTimeoutError, HttpError, NetworkError
from ..logger import crawler_logger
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

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
