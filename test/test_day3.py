import asyncio

from src.exceptions import (
    HttpError,
)
from src.models.crawler import CrawlerQueue

# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

# --- Priority Queue ---

async def test_crawler_queue_priority_order():
    """
    Test that CrawlerQueue retrieves URLs by priority (lower value = higher priority).
    """
    queue = CrawlerQueue()
    queue.add_url("low_priority", priority=5)
    queue.add_url("high_priority", priority=0)
    queue.add_url("mid_priority", priority=3)

    assert await queue.get_next() == "high_priority"
    assert await queue.get_next() == "mid_priority"
    assert await queue.get_next() == "low_priority"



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

async def test_depth_limit_respected(default_crawler):
    """Test that crawl does not exceed max_depth."""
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    await default_crawler.crawl(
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

# --- URL Filtering ---

async def test_url_filtering_same_domain_only(default_crawler):
    """Test that same_domain_only filters out external domains."""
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    await default_crawler.crawl(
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


async def test_url_filtering_exclude_patterns(default_crawler):
    """Test that exclude_patterns filters out matching URLs."""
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    await default_crawler.crawl(
        start_urls=["https://example.com/start"],
        max_pages=100,
        max_depth=2,
        same_domain_only=True,
        exclude_patterns=["/private"],
    )

    assert "https://example.com/public" in crawled
    assert "https://example.com/private" not in crawled


async def test_url_filtering_include_patterns(default_crawler):
    """Test that include_patterns only allows matching URLs."""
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    await default_crawler.crawl(
        start_urls=["https://example.com/public/start"],
        max_pages=100,
        max_depth=2,
        same_domain_only=True,
        include_patterns=["/public"],
    )

    assert "https://example.com/public/start" in crawled
    assert "https://example.com/public/page" in crawled
    assert "https://example.com/other/page" not in crawled

# --- No Duplicates in visited_urls ---

async def test_no_duplicate_visited_urls(default_crawler):
    """Test that visited_urls contains no duplicates even with circular links."""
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    await default_crawler.crawl(
        start_urls=["https://example.com/a"],
        max_pages=100,
        max_depth=5,
        same_domain_only=True,
    )

    # No duplicates in visited_urls set
    assert len(default_crawler.visited_urls) == len(set(default_crawler.visited_urls))
    # Each URL crawled exactly once despite circular links
    assert crawled.count("https://example.com/a") == 1
    assert crawled.count("https://example.com/b") == 1
    assert len(crawled) == 2

# --- max_pages limit in parallel work ---

async def test_max_pages_not_exceeded_with_parallel_workers(default_crawler):
    """crawl() must not return more than max_pages results.

    Regression test: several workers simultaneously passed
    the max_pages check and each appended a result,
    so five parallel start URLs with max_pages=1 returned five pages.
    """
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    results = await default_crawler.crawl(
        start_urls=[f"https://example.com/page{i}" for i in range(5)],
        max_pages=1,
        max_depth=0,
    )

    # Only one result may be collected, even though all five
    # workers started processing their URLs in parallel
    assert len(results) == 1


async def test_max_pages_slot_released_on_failure(default_crawler):
    """A failed URL must release its max_pages slot for another URL.

    If the reserved slot is not returned on failure, the crawl can end
    with fewer than max_pages results even though other URLs were ready.
    """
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

    default_crawler.fetch_and_parse = mock_fetch_and_parse

    results = await default_crawler.crawl(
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
