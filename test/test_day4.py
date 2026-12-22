import time
from unittest.mock import AsyncMock, MagicMock, patch

from src.politeness.rate_limiter import RateLimiter
from src.politeness.robots_parser import RobotsParser

from .mocks import (
    _MockResponse,
    _MockSession,
    _MockSessionWithHeaders,
)

# ======================================
# Day 4: Rate Limiting and Politeness Rules
# ======================================

async def test_user_agent_header_sent(crawler_factory):
    """Test that the specified User-Agent header is sent with requests."""
    crawler = await crawler_factory(max_concurrent=5, user_agent="MyBot/1.0")

    response = _MockResponse(text="<html>ok</html>")
    session = _MockSessionWithHeaders(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        await crawler.fetch_url("https://example.com")

    assert session.captured == ["MyBot/1.0"]


async def test_user_agent_rotation(crawler_factory):
    """Test that user agent rotation cycles through the provided list."""
    crawler = await crawler_factory(
        max_concurrent=5,
        user_agents=["BotA/1.0", "BotB/2.0", "BotC/3.0"],
        rotate_user_agent=True,
    )
    response = _MockResponse(text="<html>ok</html>")
    session = _MockSessionWithHeaders(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        await crawler.fetch_url("https://example.com/a")
        await crawler.fetch_url("https://example.com/b")
        await crawler.fetch_url("https://example.com/c")
    assert session.captured == ["BotA/1.0", "BotB/2.0", "BotC/3.0"]


async def test_user_agent_rotation_wraps_around(crawler_factory):
    """Test that user agent rotation wraps around after exhausting the list."""
    crawler = await crawler_factory(
        max_concurrent=5,
        user_agents=["BotA/1.0", "BotB/2.0"],
        rotate_user_agent=True,
    )
    response = _MockResponse(text="<html>ok</html>")
    session = _MockSessionWithHeaders(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        await crawler.fetch_url("https://example.com/a")
        await crawler.fetch_url("https://example.com/b")
        await crawler.fetch_url("https://example.com/c")
    assert session.captured == ["BotA/1.0", "BotB/2.0", "BotA/1.0"]


async def test_robots_respects_specific_user_agent(crawler_factory):
    """Test that the crawler respects robots.txt rules for a specific user agent."""
    crawler = await crawler_factory(
        max_concurrent=5,
        user_agent="MyBot/1.0",
        respect_robots=True,
    )

    mock_robots = MagicMock()
    mock_robots.user_agent = "MyBot/1.0"
    mock_robots.fetch_robots = AsyncMock(
        return_value={"rules": [], "crawl_delay": None}
    )
    mock_robots.can_fetch = MagicMock(return_value=True)
    crawler.politeness.robots_parser = mock_robots
    crawler.politeness.respect_robots = True
    response = _MockResponse(text="<html>ok</html>")
    session = _MockSession(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        await crawler.fetch_url("https://example.com/page")
    mock_robots.can_fetch.assert_called_with(
        "https://example.com/page", "MyBot/1.0"
    )


async def test_rate_limiter_single_domain():
    """Test rate limiting enforces min interval for a single domain."""
    limiter = RateLimiter(requests_per_second=10.0, per_domain=True)

    start = time.monotonic()
    await limiter.acquire("example.com")
    await limiter.acquire("example.com")
    elapsed = time.monotonic() - start
    # 2 requests at 10 req/s => min interval 0.1s between them
    assert elapsed >= 0.09, f"Expected >= 0.09s, got {elapsed:.3f}s"


async def test_rate_limiter_global():
    """Test rate limiting with per_domain=False applies a global limit."""
    limiter = RateLimiter(requests_per_second=10.0, per_domain=False)

    start = time.monotonic()
    await limiter.acquire("example.com")
    await limiter.acquire("other.com")
    elapsed = time.monotonic() - start
    assert elapsed >= 0.09, f"Expected >= 0.09s, got {elapsed:.3f}s"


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


async def test_min_delay_respected(crawler_factory):
    """Test that AsyncCrawler respects min_delay between requests."""
    crawler = await crawler_factory(max_concurrent=5, min_delay=0.05)

    response = _MockResponse(text="<html>ok</html>")
    session = _MockSession(response)
    with patch.object(crawler.http_client, "get_session", return_value=session):
        start = time.monotonic()
        await crawler.fetch_url("https://example.com/a")
        await crawler.fetch_url("https://example.com/b")
        elapsed = time.monotonic() - start
    assert elapsed >= 0.04, f"Expected >= 0.04s, got {elapsed:.3f}s"
