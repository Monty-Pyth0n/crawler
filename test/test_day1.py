import asyncio
import time
from unittest.mock import MagicMock, patch

import pytest

from src.exceptions import (
    CrawlerTimeoutError,
    HttpError,
)

from .mocks import (
    _MockGetTimeout,
    _MockResponse,
    _MockSession,
)

# ======================================
# Day 1: Basic Asynchronous HTTP Client
# ======================================

#default_crawler = AsyncCrawler(max_concurrent=5)
async def test_fetch_url_valid(default_crawler):
    """Test downloading a valid URL."""
    response = _MockResponse(text="<html>Hello World</html>")
    session = _MockSession(response)
    with patch.object(default_crawler.http_client, "get_session", return_value=session):
        result = await default_crawler.fetch_url("https://example.com")
        assert result == "<html>Hello World</html>"


async def test_fetch_url_nonexistent(default_crawler):
    """Test handling a nonexistent URL (HTTP 404)."""
    from aiohttp import ClientResponseError

    response = _MockResponse(
        status=404,
        raise_for_status_side_effect=ClientResponseError(
            request_info=MagicMock(), history=(), status=404
        )
    )
    session = _MockSession(response)
    with patch.object(default_crawler.http_client, "get_session", return_value=session):
        with pytest.raises(HttpError):
            await default_crawler.fetch_url("https://example.com/nonexistent")


async def test_fetch_url_timeout(default_crawler):
    """Test handling a request timeout."""
    session = _MockSession(None)
    session.request = lambda method, url, **kwargs: _MockGetTimeout()
    with patch.object(default_crawler.http_client, "get_session", return_value=session):
        with pytest.raises(CrawlerTimeoutError):
            await default_crawler.fetch_url("https://example.com/slow")



async def test_fetch_urls_multiple(default_crawler):
    """Test downloading multiple URLs in parallel."""
    async def mock_fetch(url):
        await asyncio.sleep(0.01)
        return f"content of {url}"

    with patch.object(default_crawler, "fetch_url", side_effect=mock_fetch):
        urls = [
            "https://example.com/1",
            "https://example.com/2",
            "https://example.com/3",
        ]
        results = await default_crawler.fetch_urls(urls)
        assert len(results) == 3
        for url in urls:
            assert url in results
            assert results[url] == f"content of {url}"


async def test_parallel_faster_than_sequential(default_crawler):
    """Compare sequential and parallel download times."""
    async def mock_fetch(url):
        await asyncio.sleep(0.05)
        return f"content of {url}"

    urls = [
        "https://example.com/1",
        "https://example.com/2",
        "https://example.com/3",
        "https://example.com/4",
        "https://example.com/5",
    ]

    # Sequential
    with patch.object(default_crawler, "fetch_url", side_effect=mock_fetch):
        start = time.perf_counter()
        for url in urls:
            await default_crawler.fetch_url(url)
        sequential_time = time.perf_counter() - start

    # Parallel
    with patch.object(default_crawler, "fetch_url", side_effect=mock_fetch):
        start = time.perf_counter()
        await default_crawler.fetch_urls(urls)
        parallel_time = time.perf_counter() - start

    assert parallel_time < sequential_time
