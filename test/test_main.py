import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.exceptions import (
    CrawlerTimeoutError,
    HttpError,
    NetworkError,
    PermanentError,
    TransientError,
)
from src.models import AsyncCrawler
from src.models.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
)
from src.models.crawler import CrawlerQueue
from src.models.html_parser import HTMLParser
from src.models.rate_limiter import RateLimiter
from src.models.retry_strategy import RetryStrategy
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

# --- max_pages limit in parallel work ---

def test_max_pages_not_exceeded_with_parallel_workers():
    """crawl() must not return more than max_pages results.

    Regression test: several workers simultaneously passed
    the max_pages check and each appended a result,
    so five parallel start URLs with max_pages=1 returned five pages.
    """
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            async def mock_fetch_and_parse(url):
                # Simulate parallel work so that several workers are inside
                # fetch_and_parse at the same time
                await asyncio.sleep(0.05)
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": [],
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            results = await crawler.crawl(
                start_urls=[f"https://example.com/page{i}" for i in range(5)],
                max_pages=1,
                max_depth=0,
            )

            # Only one result may be collected, even though all five
            # workers started processing their URLs in parallel
            assert len(results) == 1
        finally:
            await crawler.close()

    asyncio.run(_run())


def test_max_pages_slot_released_on_failure():
    """A failed URL must release its max_pages slot for another URL.

    If the reserved slot is not returned on failure, the crawl can end
    with fewer than max_pages results even though other URLs were ready.
    """
    async def _run():
        crawler = AsyncCrawler(max_concurrent=5)
        try:
            async def mock_fetch_and_parse(url):
                if url == "https://example.com/fail":
                    raise HttpError("HTTP 404 for https://example.com/fail")
                await asyncio.sleep(0.05)
                return {
                    "url": url,
                    "title": "Test",
                    "text": "content",
                    "links": [],
                    "metadata": {},
                }

            crawler.fetch_and_parse = mock_fetch_and_parse

            results = await crawler.crawl(
                start_urls=[
                    "https://example.com/fail",
                    "https://example.com/ok1",
                    "https://example.com/ok2",
                ],
                max_pages=1,
                max_depth=0,
            )

            # The failed URL released its slot, so another URL filled it
            assert len(results) == 1
            assert results[0]["url"] != "https://example.com/fail"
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

# ======================================
# Day 5: Error Handling and Automatic Retries
# ======================================

def test_retry_strategy_success_first_attempt():
    """Test that a successful callable is returned without retries."""
    async def _test():
        strategy = RetryStrategy(max_retries=3)

        async def coro() -> str:
            return "success"

        result = await strategy.execute_with_retry(coro)
        assert result == "success"

    asyncio.run(_test())


def test_retry_strategy_retries_then_succeeds():
    """Test that retries occur and the eventual success is returned."""
    async def _test():
        calls: list[int] = []

        async def flaky() -> str:
            calls.append(1)
            if len(calls) < 3:
                raise NetworkError("temporary failure")
            return "ok"

        strategy = RetryStrategy(
            max_retries=5, backoff_factor=0.0, retry_on=[NetworkError]
        )
        result = await strategy.execute_with_retry(flaky)
        assert result == "ok"
        assert len(calls) == 3

    asyncio.run(_test())


def test_retry_strategy_exhausts_retries():
    """Test that the last exception is re-raised when retries are exhausted."""
    async def _test():
        async def always_fail() -> str:
            raise NetworkError("always fails")

        strategy = RetryStrategy(
            max_retries=2, backoff_factor=0.0, retry_on=[NetworkError]
        )
        with pytest.raises(NetworkError):
            await strategy.execute_with_retry(always_fail)

    asyncio.run(_test())


def test_retry_strategy_does_not_retry_non_matching_error():
    """Test that errors not listed in retry_on are not retried."""
    async def _test():
        calls: list[int] = []

        async def fail_permanent() -> str:
            calls.append(1)
            raise ValueError("permanent error")

        strategy = RetryStrategy(
            max_retries=3, backoff_factor=0.0, retry_on=[NetworkError]
        )
        with pytest.raises(ValueError):
            await strategy.execute_with_retry(fail_permanent)
        assert len(calls) == 1

    asyncio.run(_test())


def test_retry_strategy_default_retries_all_exceptions():
    """Test that retry_on=None retries any exception."""
    async def _test():
        calls: list[int] = []

        async def flaky() -> str:
            calls.append(1)
            raise ValueError("transient-ish error")

        strategy = RetryStrategy(max_retries=2, backoff_factor=0.0)
        with pytest.raises(ValueError):
            await strategy.execute_with_retry(flaky)
        assert len(calls) == 3  # initial attempt + 2 retries

    asyncio.run(_test())


def test_retry_strategy_exponential_backoff_delays():
    """Test that delays between retries grow exponentially."""
    async def _test():
        recorded_delays: list[float] = []

        async def fake_sleep(delay: float) -> None:
            recorded_delays.append(delay)

        async def always_fail() -> str:
            raise NetworkError("always fails")

        strategy = RetryStrategy(
            max_retries=3, backoff_factor=2.0, retry_on=[NetworkError]
        )
        with patch(
            "src.models.retry_strategy.asyncio.sleep", new=fake_sleep
        ):
            with pytest.raises(NetworkError):
                await strategy.execute_with_retry(always_fail)

        # 4 attempts total, 3 retries with delays 2**0, 2**1, 2**2
        assert recorded_delays == [1.0, 2.0, 4.0]

    asyncio.run(_test())


def test_retry_strategy_invalid_max_retries():
    """Test that negative max_retries is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(max_retries=-1)


def test_retry_strategy_invalid_backoff_factor():
    """Test that negative backoff_factor is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(backoff_factor=-1.5)


def test_retry_strategy_per_type_max_retries():
    """Test that per-type max_retries overrides the global limit."""
    async def _test():
        calls: list[int] = []

        async def flaky() -> str:
            calls.append(1)
            raise TransientError("temporary")

        # Global max_retries=5, but TransientError limited to 2 retries (3 attempts)
        strategy = RetryStrategy(
            max_retries=5,
            backoff_factor=0.0,
            retry_on=[TransientError],
            retry_config={TransientError: {"max_retries": 2}},
        )
        with pytest.raises(TransientError):
            await strategy.execute_with_retry(flaky)
        assert len(calls) == 3  # initial + 2 retries

    asyncio.run(_test())


def test_retry_strategy_per_type_backoff_factor():
    """Test that per-type backoff_factor overrides the global value."""
    async def _test():
        recorded_delays: list[float] = []

        async def fake_sleep(delay: float) -> None:
            recorded_delays.append(delay)

        async def flaky() -> str:
            raise TransientError("temporary")

        strategy = RetryStrategy(
            max_retries=3,
            backoff_factor=2.0,
            retry_on=[TransientError],
            retry_config={TransientError: {"backoff_factor": 3.0}},
        )
        with patch(
            "src.models.retry_strategy.asyncio.sleep", new=fake_sleep
        ):
            with pytest.raises(TransientError):
                await strategy.execute_with_retry(flaky)

        # 3 retries with delays 3**0, 3**1, 3**2
        assert recorded_delays == [1.0, 3.0, 9.0]

    asyncio.run(_test())


def test_retry_strategy_per_type_invalid_max_retries():
    """Test that negative per-type max_retries is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(
            max_retries=3,
            retry_config={TransientError: {"max_retries": -1}},
        )


def test_retry_strategy_per_type_invalid_backoff_factor():
    """Test that negative per-type backoff_factor is rejected."""
    with pytest.raises(ValueError):
        RetryStrategy(
            max_retries=3,
            retry_config={TransientError: {"backoff_factor": -1.0}},
        )


def test_circuit_breaker_closed_by_default():
    """A fresh circuit breaker starts in CLOSED state and allows requests."""
    cb = CircuitBreaker()
    assert cb.get_state("example.com") == CircuitState.CLOSED
    assert cb.allow_request("example.com") is True


def test_circuit_breaker_records_success_and_failure():
    """record_success / record_failure update counters without opening."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_success("example.com")
    cb.record_success("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.CLOSED


def test_circuit_breaker_opens_after_threshold():
    """Once the error rate reaches failure_threshold, the circuit opens."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN


def test_circuit_breaker_rejects_when_open():
    """While OPEN, allow_request returns False and call raises."""
    cb = CircuitBreaker(failure_threshold=0.5, recovery_timeout=60.0)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN
    assert cb.allow_request("example.com") is False

    async def _run() -> None:
        async def fail():
            raise ValueError("boom")

        with pytest.raises(CircuitBreakerOpenError):
            await cb.call("example.com", fail)

    asyncio.run(_run())


def test_circuit_breaker_recovers_after_timeout():
    """After recovery_timeout, OPEN transitions to HALF_OPEN and can close."""
    cb = CircuitBreaker(failure_threshold=1.0, recovery_timeout=0.01)
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    async def _run() -> None:
        await asyncio.sleep(0.02)

        async def succeed() -> str:
            return "ok"

        assert cb.allow_request("example.com") is True
        assert cb.get_state("example.com") == CircuitState.HALF_OPEN
        result = await cb.call("example.com", succeed)
        assert result == "ok"
        assert cb.get_state("example.com") == CircuitState.CLOSED

    asyncio.run(_run())


def test_circuit_breaker_half_open_failure_reopens():
    """A failed HALF_OPEN probe immediately re-opens the circuit."""
    cb = CircuitBreaker(failure_threshold=1.0, recovery_timeout=0.01)
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    async def _run() -> None:
        await asyncio.sleep(0.02)
        assert cb.get_state("example.com") == CircuitState.HALF_OPEN

        async def fail() -> str:
            raise ValueError("boom")

        with pytest.raises(ValueError):
            await cb.call("example.com", fail)
        assert cb.get_state("example.com") == CircuitState.OPEN

    asyncio.run(_run())


def test_circuit_breaker_per_domain_independence():
    """Opening the circuit for one domain does not block another."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("bad.com")
    cb.record_failure("bad.com")
    assert cb.get_state("bad.com") == CircuitState.OPEN
    assert cb.get_state("good.com") == CircuitState.CLOSED
    assert cb.allow_request("good.com") is True


def test_circuit_breaker_call_records_outcome():
    """call() records success and failure outcomes automatically."""
    cb = CircuitBreaker(failure_threshold=0.5)

    async def _run() -> None:
        async def succeed() -> str:
            return "ok"

        async def fail() -> str:
            raise ValueError("boom")

        result = await cb.call("example.com", succeed)
        assert result == "ok"
        assert cb.get_state("example.com") == CircuitState.CLOSED

        with pytest.raises(ValueError):
            await cb.call("example.com", fail)
        # 1 success + 1 failure = 0.5 error rate >= 0.5 threshold -> OPEN
        assert cb.get_state("example.com") == CircuitState.OPEN

    asyncio.run(_run())


def test_circuit_breaker_unexpected_exception_does_not_record():
    """Exceptions not in expected_exceptions propagate without affecting state."""
    cb = CircuitBreaker(
        failure_threshold=0.5, expected_exceptions=(ValueError,)
    )

    async def _run() -> None:
        async def raise_type_error() -> str:
            raise TypeError("not expected")

        with pytest.raises(TypeError):
            await cb.call("example.com", raise_type_error)
        assert cb.get_state("example.com") == CircuitState.CLOSED

    asyncio.run(_run())


def test_circuit_breaker_reset():
    """reset() clears the circuit state for a domain or all domains."""
    cb = CircuitBreaker(failure_threshold=0.5)
    cb.record_failure("example.com")
    cb.record_failure("example.com")
    assert cb.get_state("example.com") == CircuitState.OPEN

    cb.reset("example.com")
    assert cb.get_state("example.com") == CircuitState.CLOSED

    cb.record_failure("a.com")
    cb.record_failure("a.com")
    cb.record_failure("b.com")
    cb.record_failure("b.com")
    cb.reset()
    assert cb.get_state("a.com") == CircuitState.CLOSED
    assert cb.get_state("b.com") == CircuitState.CLOSED


def test_circuit_breaker_invalid_threshold():
    """Invalid constructor arguments are rejected."""
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=1.5)
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=-0.1)
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout=-1.0)
    with pytest.raises(ValueError):
        CircuitBreaker(half_open_max_calls=0)


def test_async_crawler_circuit_breaker_blocks_domain():
    """AsyncCrawler with circuit breaker blocks requests to a failing domain."""
    from unittest.mock import MagicMock

    from aiohttp import ClientResponseError

    async def _run() -> None:
        cb = CircuitBreaker(failure_threshold=1.0)
        crawler = AsyncCrawler(max_concurrent=5, circuit_breaker=cb)
        try:
            response = _MockResponse(
                raise_for_status_side_effect=ClientResponseError(
                    request_info=MagicMock(), history=(), status=503
                )
            )
            session = _MockSession(response)
            with patch.object(crawler, "_get_session", return_value=session):
                # First failing request opens the circuit
                # (1 failure / 1 total = 1.0 >= 1.0)
                with pytest.raises(TransientError):
                    await crawler.fetch_url("https://bad.com/page")
                assert cb.get_state("bad.com") == CircuitState.OPEN

                # Circuit is now OPEN: subsequent requests are rejected
                # before any HTTP call
                with pytest.raises(CircuitBreakerOpenError):
                    await crawler.fetch_url("https://bad.com/page2")
        finally:
            await crawler.close()

    asyncio.run(_run())


def test_retry_on_timeout() -> None:
    """Test retries on timeouts."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 2:
            raise CrawlerTimeoutError("timeout")
        return "ok"

    strategy = RetryStrategy(
        max_retries=5, backoff_factor=0.0, retry_on=[CrawlerTimeoutError]
    )
    result = asyncio.run(strategy.execute_with_retry(flaky))
    assert result == "ok"
    assert len(calls) == 2


def test_retry_on_503() -> None:
    """Test retries on 503 Service Unavailable."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 2:
            raise TransientError("503 Service Unavailable")
        return "ok"

    strategy = RetryStrategy(
        max_retries=5, backoff_factor=0.0, retry_on=[TransientError]
    )
    result = asyncio.run(strategy.execute_with_retry(flaky))
    assert result == "ok"
    assert len(calls) == 2


def test_404_not_retried() -> None:
    """Verify that 404 errors are not retried (PermanentError)."""
    calls: list[int] = []

    async def fail_404() -> str:
        calls.append(1)
        raise PermanentError("404 Not Found")

    strategy = RetryStrategy(
        max_retries=3, backoff_factor=0.0, retry_on=[TransientError]
    )
    with pytest.raises(PermanentError):
        asyncio.run(strategy.execute_with_retry(fail_404))
    assert len(calls) == 1  # no retries for permanent errors


def test_error_statistics_tracked() -> None:
    """Verify error statistics are tracked correctly."""
    strategy = RetryStrategy(max_retries=3, backoff_factor=0.0)

    async def flaky() -> str:
        raise TransientError("always fails")

    with pytest.raises(TransientError):
        asyncio.run(strategy.execute_with_retry(flaky))

    stats = strategy.stats.snapshot()
    assert stats["total_attempts"] == 4  # 1 initial + 3 retries
    assert stats["total_errors"] == 4
    assert stats["errors_by_type"]["TransientError"] == 4
    assert stats["successful_retries"] == 0


def test_successful_retries_statistic() -> None:
    """Verify successful retries are counted in statistics."""
    calls: list[int] = []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise NetworkError("temporary")
        return "ok"

    strategy = RetryStrategy(max_retries=5, backoff_factor=0.0)
    result = asyncio.run(strategy.execute_with_retry(flaky))
    assert result == "ok"
    stats = strategy.stats.snapshot()
    assert stats["total_attempts"] == 3
    assert stats["total_errors"] == 2
    assert stats["successful_retries"] == 1

