import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.exceptions import CrawlerTimeoutError, HttpError
from src.models import AsyncCrawler
from src.models.html_parser import HTMLParser

# ======================================
# Day 1: Basic Asynchronous HTTP Client
# ======================================

class _MockResponse:
    def __init__(self, text="<html>ok</html>", raise_for_status_side_effect=None):
        self.text = AsyncMock(return_value=text)
        self.raise_for_status = MagicMock(side_effect=raise_for_status_side_effect)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _MockGet:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *args):
        return None


class _MockSession:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def get(self, url):
        return _MockGet(self._response)


def test_fetch_url_valid():
    """Test downloading a valid URL."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            response = _MockResponse(text="<html>Hello World</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                result = await crawler.fetch_url("https://example.com")
                assert result == "<html>Hello World</html>"
        finally:
            await crawler.close()

    asyncio.run(_test())


def test_fetch_url_nonexistent():
    """Test handling a nonexistent URL (HTTP 404)."""
    from aiohttp import ClientResponseError

    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            response = _MockResponse(
                raise_for_status_side_effect=ClientResponseError(
                    request_info=MagicMock(), history=(), status=404
                )
            )
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                with pytest.raises(HttpError):
                    await crawler.fetch_url("https://example.com/nonexistent")
        finally:
            await crawler.close()

    asyncio.run(_test())


class _MockGetTimeout(_MockGet):
    def __init__(self):
        super().__init__(None)

    async def __aenter__(self):
        raise asyncio.TimeoutError()

    async def __aexit__(self, *args):
        return None


def test_fetch_url_timeout():
    """Test handling a request timeout."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            session = _MockSession(None)
            session.get = lambda url: _MockGetTimeout()
            with patch.object(crawler, "_get_session", return_value=session):
                with pytest.raises(CrawlerTimeoutError):
                    await crawler.fetch_url("https://example.com/slow")
        finally:
            await crawler.close()

    asyncio.run(_test())


def test_fetch_urls_multiple():
    """Test downloading multiple URLs in parallel."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            async def mock_fetch(url):
                await asyncio.sleep(0.01)
                return f"content of {url}"

            with patch.object(crawler, "fetch_url", side_effect=mock_fetch):
                urls = [
                    "https://example.com/1",
                    "https://example.com/2",
                    "https://example.com/3",
                ]
                results = await crawler.fetch_urls(urls)
                assert len(results) == 3
                for url in urls:
                    assert url in results
                    assert results[url] == f"content of {url}"
        finally:
            await crawler.close()

    asyncio.run(_test())


def test_parallel_faster_than_sequential():
    """Compare sequential and parallel download times."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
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
            with patch.object(crawler, "fetch_url", side_effect=mock_fetch):
                start = time.perf_counter()
                for url in urls:
                    await crawler.fetch_url(url)
                sequential_time = time.perf_counter() - start

            # Parallel
            with patch.object(crawler, "fetch_url", side_effect=mock_fetch):
                start = time.perf_counter()
                await crawler.fetch_urls(urls)
                parallel_time = time.perf_counter() - start

            assert parallel_time < sequential_time
        finally:
            await crawler.close()

    asyncio.run(_test())

# ======================================
# Day 2: HTML Parsing and Data Extraction
# ======================================

def test_parse_html_valid():
    """Test parsing valid HTML."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            html = """
            <html>
                <head><title>Test Page</title></head>
                <body>
                    <h1>Heading</h1>
                    <p>Some text</p>
                    <a href="/page1">Link 1</a>
                    <a href="https://example.com/page2">Link 2</a>
                </body>
            </html>
            """
            parsed = await crawler._parser.parse_html(html, "https://example.com")
            assert parsed["url"] == "https://example.com"
            assert parsed["metadata"]["title"] == "Test Page"
            assert "Heading" in parsed["text"]
            assert "Some text" in parsed["text"]
            assert len(parsed["links"]) == 2
        finally:
            await crawler.close()

    asyncio.run(_test())


def test_parse_html_malformed():
    """Test handling malformed HTML."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            html = "<html><body><p>Unclosed paragraph"
            parsed = await crawler._parser.parse_html(html, "https://example.com")
            assert parsed["url"] == "https://example.com"
            assert "Unclosed paragraph" in parsed["text"]
        finally:
            await crawler.close()

    asyncio.run(_test())


def test_extract_links():
    """Test link extraction."""
    from bs4 import BeautifulSoup

    parser = HTMLParser()
    soup = BeautifulSoup(
        '<html><body><a href="/relative">Relative</a><a href="https://other.com">External</a></body></html>',
        "html.parser",
    )
    links = parser.extract_links(soup, "https://example.com")
    assert "https://example.com/relative" in links
    assert "https://other.com" in links


def test_relative_url_conversion():
    """Verify relative URL conversion."""
    from bs4 import BeautifulSoup

    parser = HTMLParser()
    soup = BeautifulSoup(
        """
        <html>
            <body>
                <a href="/about">About</a><a href="contact">Contact</a>
            </body>
        </html>
        """,
        "html.parser",
    )
    links = parser.extract_links(soup, "https://example.com")
    assert "https://example.com/about" in links
    assert "https://example.com/contact" in links
