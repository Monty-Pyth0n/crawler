import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.exceptions import CrawlerTimeoutError, HttpError
from src.models import AsyncCrawler
from src.models.crawler import CrawlerQueue
from src.models.html_parser import HTMLParser
from src.models.rate_limiter import RateLimiter
from src.models.robots_parser import RobotsParser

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

    def get(self, url, **kwargs):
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
            session.get = lambda url, **kwargs: _MockGetTimeout()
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


# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

# --- Priority Queue ---

def test_crawler_queue_priority_order():
    """
    Test that CrawlerQueue retrieves URLs by priority (lower value = higher priority).
    """
    queue = CrawlerQueue()
    queue.add_url("low_priority", priority=5)
    queue.add_url("high_priority", priority=0)
    queue.add_url("mid_priority", priority=3)

    async def _run():
        assert await queue.get_next() == "high_priority"
        assert await queue.get_next() == "mid_priority"
        assert await queue.get_next() == "low_priority"

    asyncio.run(_run())


def test_crawler_queue_no_duplicate_urls():
    """Test that CrawlerQueue does not add the same URL twice."""
    queue = CrawlerQueue()
    queue.add_url("https://example.com", priority=0)
    queue.add_url("https://example.com", priority=1)  # duplicate, should be ignored

    async def _run():
        first = await queue.get_next()
        assert first == "https://example.com"

    asyncio.run(_run())

# --- Depth Limit ---

def test_depth_limit_respected():
    """Test that crawl does not exceed max_depth."""
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            crawled = []

            async def mock_fetch_and_parse(url):
                crawled.append(url)
                if url.endswith("/start"):
                    next_url = "https://example.com/level1"
                elif url.endswith("/level1"):
                    next_url = "https://example.com/level2"
                else:
                    next_url = None
                links = [next_url] if next_url else []
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": links,
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            await crawler.crawl(
                start_urls=["https://example.com/start"],
                max_pages=100,
                max_depth=1,
                same_domain_only=True,
            )

            # Depth 0: start crawled; Depth 1: level1 crawled (linked from start)
            # Depth 2: level2 should NOT be crawled (max_depth=1)
            assert "https://example.com/start" in crawled
            assert "https://example.com/level1" in crawled
            assert "https://example.com/level2" not in crawled
        finally:
            await crawler.close()

    asyncio.run(_run())

# --- URL Filtering ---

def test_url_filtering_same_domain_only():
    """Test that same_domain_only filters out external domains."""
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            crawled = []

            async def mock_fetch_and_parse(url):
                crawled.append(url)
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": [
                        "https://example.com/internal",
                        "https://other.com/external",
                    ],
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            await crawler.crawl(
                start_urls=["https://example.com/start"],
                max_pages=100,
                max_depth=2,
                same_domain_only=True,
            )

            # All crawled URLs should be on example.com
            for url in crawled:
                assert "example.com" in url
            # other.com should never be crawled
            assert not any("other.com" in url for url in crawled)
        finally:
            await crawler.close()

    asyncio.run(_run())


def test_url_filtering_exclude_patterns():
    """Test that exclude_patterns filters out matching URLs."""
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            crawled = []

            async def mock_fetch_and_parse(url):
                crawled.append(url)
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": [
                        "https://example.com/public",
                        "https://example.com/private",
                    ],
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            await crawler.crawl(
                start_urls=["https://example.com/start"],
                max_pages=100,
                max_depth=2,
                same_domain_only=True,
                exclude_patterns=["/private"],
            )

            assert "https://example.com/public" in crawled
            assert "https://example.com/private" not in crawled
        finally:
            await crawler.close()

    asyncio.run(_run())


def test_url_filtering_include_patterns():
    """Test that include_patterns only allows matching URLs."""
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            crawled = []

            async def mock_fetch_and_parse(url):
                crawled.append(url)
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": [
                        "https://example.com/public/page",
                        "https://example.com/other/page",
                    ],
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            await crawler.crawl(
                start_urls=["https://example.com/public/start"],
                max_pages=100,
                max_depth=2,
                same_domain_only=True,
                include_patterns=["/public"],
            )

            assert "https://example.com/public/start" in crawled
            assert "https://example.com/public/page" in crawled
            assert "https://example.com/other/page" not in crawled
        finally:
            await crawler.close()

    asyncio.run(_run())

# --- No Duplicates in visited_urls ---

def test_no_duplicate_visited_urls():
    """Test that visited_urls contains no duplicates even with circular links."""
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            crawled = []

            async def mock_fetch_and_parse(url):
                crawled.append(url)
                if url == "https://example.com/a":
                    links = ["https://example.com/b"]
                elif url == "https://example.com/b":
                    links = ["https://example.com/a"]  # circular back to A
                else:
                    links = []
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": links,
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            await crawler.crawl(
                start_urls=["https://example.com/a"],
                max_pages=100,
                max_depth=5,
                same_domain_only=True,
            )

            # No duplicates in visited_urls set
            assert len(crawler.visited_urls) == len(set(crawler.visited_urls))
            # Each URL crawled exactly once despite circular links
            assert crawled.count("https://example.com/a") == 1
            assert crawled.count("https://example.com/b") == 1
            assert len(crawled) == 2
        finally:
            await crawler.close()

    asyncio.run(_run())

# ======================================
# Day 4: Rate Limiting and Politeness Rules
# ======================================

def test_user_agent_header_sent():
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5, user_agent="MyBot/1.0")
        try:
            captured: dict = {}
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
                def get(self, url, **kwargs):
                    captured["headers"] = kwargs.get("headers")
                    return _MockGet(self._response)
            response = _MockResponse(text="<html>ok</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                await crawler.fetch_url("https://example.com")
            assert captured["headers"] == {"User-Agent": "MyBot/1.0"}
        finally:
            await crawler.close()
    asyncio.run(_test())
def test_user_agent_rotation():
    async def _test():
        crawler = AsyncCrawler(
            max_concurrent=5,
            user_agents=["BotA/1.0", "BotB/2.0", "BotC/3.0"],
            rotate_user_agent=True,
        )
        try:
            captured: list = []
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
                def get(self, url, **kwargs):
                    captured.append(kwargs.get("headers", {}).get("User-Agent"))
                    return _MockGet(self._response)
            response = _MockResponse(text="<html>ok</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                await crawler.fetch_url("https://example.com/a")
                await crawler.fetch_url("https://example.com/b")
                await crawler.fetch_url("https://example.com/c")
            assert captured == ["BotA/1.0", "BotB/2.0", "BotC/3.0"]
        finally:
            await crawler.close()
    asyncio.run(_test())
def test_user_agent_rotation_wraps_around():
    async def _test():
        crawler = AsyncCrawler(
            max_concurrent=5,
            user_agents=["BotA/1.0", "BotB/2.0"],
            rotate_user_agent=True,
        )
        try:
            captured: list = []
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
                def get(self, url, **kwargs):
                    captured.append(kwargs.get("headers", {}).get("User-Agent"))
                    return _MockGet(self._response)
            response = _MockResponse(text="<html>ok</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                await crawler.fetch_url("https://example.com/a")
                await crawler.fetch_url("https://example.com/b")
                await crawler.fetch_url("https://example.com/c")
            assert captured == ["BotA/1.0", "BotB/2.0", "BotA/1.0"]
        finally:
            await crawler.close()
    asyncio.run(_test())
def test_robots_respects_specific_user_agent():
    async def _test():
        crawler = AsyncCrawler(
            max_concurrent=5,
            user_agent="MyBot/1.0",
            respect_robots=True,
        )
        try:
            mock_robots = MagicMock()
            mock_robots.user_agent = "MyBot/1.0"
            mock_robots.fetch_robots = AsyncMock(
                return_value={"rules": [], "crawl_delay": None}
            )
            mock_robots.can_fetch = MagicMock(return_value=True)
            crawler._robots_parser = mock_robots
            crawler._respect_robots = True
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
                def get(self, url, **kwargs):
                    return _MockGet(self._response)
            response = _MockResponse(text="<html>ok</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                await crawler.fetch_url("https://example.com/page")
            mock_robots.can_fetch.assert_called_with(
                "https://example.com/page", "MyBot/1.0"
            )
        finally:
            await crawler.close()
    asyncio.run(_test())

def test_rate_limiter_single_domain():
    """Test rate limiting enforces min interval for a single domain."""
    async def _test():
        limiter = RateLimiter(requests_per_second=10.0, per_domain=True)
        try:
            start = time.monotonic()
            await limiter.acquire("example.com")
            await limiter.acquire("example.com")
            elapsed = time.monotonic() - start
            # 2 requests at 10 req/s => min interval 0.1s between them
            assert elapsed >= 0.09, f"Expected >= 0.09s, got {elapsed:.3f}s"
        finally:
            pass
    asyncio.run(_test())


def test_rate_limiter_global():
    """Test rate limiting with per_domain=False applies a global limit."""
    async def _test():
        limiter = RateLimiter(requests_per_second=10.0, per_domain=False)
        try:
            start = time.monotonic()
            await limiter.acquire("example.com")
            await limiter.acquire("other.com")
            elapsed = time.monotonic() - start
            assert elapsed >= 0.09, f"Expected >= 0.09s, got {elapsed:.3f}s"
        finally:
            pass
    asyncio.run(_test())


def test_robots_parser_parsing():
    """Test robots.txt parsing extracts rules and crawl delay."""
    parser = RobotsParser()
    content = (
        "User-agent: *\n"
        "Disallow: /private/\n"
        "Disallow: /admin\n"
        "Allow: /public/\n"
        "Crawl-delay: 2\n"
    )
    result = parser._parse_robots_txt(content)
    assert result["crawl_delay"] == 2.0
    rules = result["rules"]
    assert any(ua == "*" and path == "/private/" and allow is False
               for ua, path, allow in rules)
    assert any(ua == "*" and path == "/admin" and allow is False
               for ua, path, allow in rules)
    assert any(ua == "*" and path == "/public/" and allow is True
               for ua, path, allow in rules)


def test_robots_parser_can_fetch_disallowed():
    """Test can_fetch returns False for disallowed URLs."""
    parser = RobotsParser()
    parser._cache["example.com"] = {
        "rules": [("*", "/private/", False), ("*", "/public/", True)],
        "crawl_delay": None,
    }
    assert parser.can_fetch("https://example.com/private/doc", "*") is False
    assert parser.can_fetch("https://example.com/public/page", "*") is True
    assert parser.can_fetch("https://example.com/allowed", "*") is True


def test_min_delay_respected():
    """Test that AsyncCrawler respects min_delay between requests."""
    async def _test():
        crawler = AsyncCrawler(max_concurrent=5, min_delay=0.05)
        try:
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
                def get(self, url, **kwargs):
                    return _MockGet(self._response)
            response = _MockResponse(text="<html>ok</html>")
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                start = time.monotonic()
                await crawler.fetch_url("https://example.com/a")
                await crawler.fetch_url("https://example.com/b")
                elapsed = time.monotonic() - start
            assert elapsed >= 0.04, f"Expected >= 0.04s, got {elapsed:.3f}s"
        finally:
            await crawler.close()
    asyncio.run(_test())

