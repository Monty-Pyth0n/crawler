import pytest_asyncio

from src.crawler import AsyncCrawler


@pytest_asyncio.fixture
async def default_crawler():
    instance = AsyncCrawler(max_concurrent=5)
    yield instance
    await instance.close()


@pytest_asyncio.fixture
async def crawler_factory():
    crawlers = []

    async def create_crawler(**kwargs):
        crawler = AsyncCrawler(**kwargs)
        crawlers.append(crawler)
        return crawler

    yield create_crawler

    for crawler in crawlers:
        await crawler.close()
