# System Architecture: Asynchronous Web Crawler

## 1. Project Overview

The Asynchronous Web Crawler is a modular Python application designed for high-performance, concurrent web page downloading and data extraction. The project is built using `asyncio` and `aiohttp` for all network operations, with `BeautifulSoup4` for HTML parsing.

**Goal:** Develop a crawler that can efficiently collect data from many web pages in parallel, handle errors, follow crawling etiquette (rate limiting, robots.txt), and save results.

**Technology stack (verified in source code):**
- `asyncio` — core asynchronous programming library
- `aiohttp` — asynchronous HTTP client with connection pooling
- `beautifulsoup4` — HTML parsing
- `pytest` — testing framework

**Project status:** Days 1–4 fully implemented; Day 5 (Error Handling and Automatic Retries) planned but not yet started. Day 4 includes complete RateLimiter and RobotsParser integration with rate monitoring, user-agent management, configurable delays, and exponential backoff.

---

## 2. Actual Project Structure

```
d:/Git/crawler/
├── src/
│   ├── __init__.py              # Empty package marker
│   ├── main.py                  # Entry point; demonstration script (Days 1–3)
│   ├── exceptions.py            # Custom exception hierarchy
│   ├── logger.py                # Logging configuration (crawler_logger, parser_logger)
│   ├── utilis.py                # Progress display utilities (display_progress, display_summary)
│   └── models/
│       ├── __init__.py          # Exports AsyncCrawler
│       ├── crawler.py           # AsyncCrawler, CrawlerQueue, SemaphoreManager
│       ├── html_parser.py       # HTMLParser
│       ├── rate_limiter.py      # RateLimiter
│       └── robots_parser.py     # RobotsParser
├── test/
│   ├── __init__.py              # Empty package marker
│   └── test_main.py             # Test suite (503 lines; tests for Days 1–3)
├── docs/
│   ├── requirements/            # Day-by-day requirements (DAY_01–DAY_05, OVERALL_ASSIGNMENT)
│   ├── AI_CONTEXT.md            # AI agent context and workflow rules
│   ├── TECHNICAL_DECISIONS.md   # Empty (technical decisions log)
│   └── SYSTEM_ARCHITECTURE.md   # This document
├── pyproject.toml               # Ruff, mypy, coverage configuration
├── requirements.txt             # Project dependencies (pytest, aiohttp, aiofiles, beautifulsoup4)
├── README.md                    # Minimal project README
└── crawl_results.json           # Output file from main.py demonstration
```

---

## 3. Core Components

### 3.1 AsyncCrawler

**File:** [`src/models/crawler.py:20`](src/models/crawler.py:20)

The central class of the crawler. Manages HTTP sessions, request execution, HTML parsing, URL crawling, state tracking, rate limiting, and robots.txt integration.

**Constructor parameters:**
- `max_concurrent: int = 10` — maximum number of concurrent requests
- `requests_per_second: float | None = None` — rate limit (enables `RateLimiter` when not `None`)
- `per_domain: bool = True` — whether rate limiting is per-domain or global
- `user_agent: str = "*"` — User-Agent sent as the `User-Agent` header on every request
- `user_agents: list[str] | None = None` — optional list of agents for rotation
- `rotate_user_agent: bool = False` — whether to cycle through `user_agents` per request

**Public methods:**
- `async fetch_url(url: str) -> str` — downloads a single page; applies rate limiting; handles `aiohttp.ClientResponseError`, `asyncio.TimeoutError`, `aiohttp.ClientError` by wrapping them in `HttpError`, `CrawlerTimeoutError`, `NetworkError` respectively
- `async fetch_urls(urls: list[str]) -> dict[str, str]` — downloads multiple URLs in parallel using `asyncio.gather`; returns only successful results
- `async fetch_and_parse(url: str) -> dict` — downloads and parses a page; returns dict with `url`, `title`, `text`, `links`, `metadata`
- `async crawl(start_urls, max_pages=100, max_depth=3, same_domain_only=False, exclude_patterns=None, include_patterns=None, respect_robots=False) -> list[dict]` — main crawling method with worker pool, queue, depth control, URL filtering, robots.txt checking
- `async close() -> None` — closes the aiohttp session

**Public state attributes:**
- `visited_urls: set[str]` — set of already visited URLs
- `failed_urls: dict[str, str]` — mapping of failed URLs to error messages
- `processed_urls: dict[str, dict]` — mapping of processed URLs to their parsed results

**Private attributes:**
- `_session: aiohttp.ClientSession | None` — lazily created HTTP session
- `_semaphore: asyncio.Semaphore` — global concurrency limiter
- `_timeout: aiohttp.ClientTimeout` — connect=10, sock_read=10, total=30
- `_ssl_context: ssl.SSLContext` — SSL context with hostname checking disabled and certificate verification set to CERT_NONE
- `_parser: HTMLParser` — HTML parser instance
- `_rate_limiter: RateLimiter | None` — rate limiter (created only if `requests_per_second` is not `None`)
- `_robots_parser: RobotsParser | None` — robots parser (lazily created when `respect_robots=True`)
- `_respect_robots: bool` — whether robots.txt is respected during crawling

**Rate monitoring state (day 4, task 7):**
- `_request_count: int` — total successful requests made
- `_request_times: list[float]` — timestamps of successful requests (capped at 1000)
- `_delay_samples: list[float]` — inter-request delay samples (capped at 1000)
- `_robots_blocked_count: int` — number of URLs blocked by robots.txt

**Additional public methods:**
- `get_monitoring_stats() -> dict` — returns `{"request_count", "request_rate_per_second", "average_delay_seconds", "robots_blocked_count"}`

### 3.2 CrawlerQueue

**File:** [`src/models/crawler.py:286`](src/models/crawler.py:286)

Priority-based URL queue for managing the crawl frontier.

**Methods:**
- `add_url(url: str, priority: int = 0, depth: int = 0) -> None` — adds a URL to the queue; skips if already in queue or already processed
- `get_url_depth(url: str) -> int` — returns the recorded depth for a URL
- `async get_next() -> str | None` — retrieves the next URL by priority (lowest first); blocks on event if queue is empty; returns `None` when closed
- `mark_processed(url: str) -> None` — marks a URL as processed
- `mark_failed(url: str, error: str) -> None` — records a URL as failed with an error message
- `get_stats() -> dict` — returns `{"queued": int, "processed": int, "failed": int}`
- `close() -> None` — signals the queue to stop; wakes waiting consumers

**Internal state:**
- `_heap: list[tuple[int, int, str]]` — priority heap of (priority, counter, url)
- `_counter: int` — monotonic counter for tie-breaking
- `_lock: asyncio.Lock` — protects heap access
- `_event: asyncio.Event` — signals when new URLs are available
- `_processed: set[str]` — set of processed URLs
- `_failed: dict[str, str]` — failed URLs with error messages
- `_in_queue: set[str]` — URLs currently in the queue
- `_url_depths: dict[str, int]` — depth per URL
- `_closed: bool` — queue closed flag

### 3.3 SemaphoreManager

**File:** [`src/models/crawler.py:340`](src/models/crawler.py:340)

Manages concurrency limits using asyncio semaphores — one global and one per domain.

**Constructor parameters:**
- `global_limit: int = 10` — global concurrent request limit
- `per_domain_limit: int = 2` — per-domain concurrent request limit

**Methods:**
- `async acquire(domain: str) -> None` — acquires both the global semaphore and the domain-specific semaphore
- `def release(domain: str) -> None` — releases both semaphores
- `def get_active_count() -> int` — returns the number of currently active tasks

**Internal state:**
- `_global_semaphore: asyncio.Semaphore` — global concurrency control
- `_per_domain_limit: int` — per-domain limit value
- `_domain_semaphores: dict[str, asyncio.Semaphore]` — per-domain semaphores, created lazily
- `_lock: asyncio.Lock` — protects domain semaphore creation
- `_active_tasks: int` — counter of active tasks

### 3.4 HTMLParser

**File:** [`src/models/html_parser.py:14`](src/models/html_parser.py:14)

Parses HTML content and extracts structured data using BeautifulSoup. CPU-bound parsing is offloaded to a thread executor via `asyncio.get_running_loop().run_in_executor()`.

**Methods:**
- `async parse_html(html: str, url: str) -> dict` — parses HTML; returns dict with `url`, `links`, `text`, `metadata`; falls back to empty soup on parse failure
- `def extract_links(soup: BeautifulSoup, base_url: str) -> list[str]` — extracts all `<a href>` links, converts to absolute URLs, filters out invalid URLs
- `def extract_text(soup: BeautifulSoup, selector: str | None = None) -> str` — extracts text content; supports optional CSS selector
- `def extract_metadata(soup: BeautifulSoup) -> dict[str, str]` — extracts `title`, `description`, `keywords` meta tags
- `def extract_images(soup: BeautifulSoup) -> list[dict[str, str]]` — extracts all `` tags with `src` and `alt` attributes
- `def extract_headings(soup: BeautifulSoup) -> list[dict[str, str]]` — extracts `h1`, `h2`, `h3` tags
- `def extract_tables(soup: BeautifulSoup) -> list[dict[str, list[list[str]]]]` — extracts table data as rows of cells
- `def extract_lists(soup: BeautifulSoup) -> list[dict[str, object]]` — extracts `ul`/`ol` lists with their items

### 3.5 RateLimiter

**File:** [`src/models/rate_limiter.py:7`](src/models/rate_limiter.py:7)

Asynchronous rate limiter that restricts request frequency. Supports per-domain or global limiting.

**Constructor parameters:**
- `requests_per_second: float = 1.0` — maximum requests per second
- `per_domain: bool = True` — whether to track limits per domain or globally

**Methods:**
- `async acquire(domain: str | None = None) -> None` — waits until a request is allowed for the given domain (or globally when `per_domain=False`)

**Internal state:**
- `_min_interval: float` — minimum interval between requests (1.0 / requests_per_second)
- `_next_allowed_time: dict[str, float]` — per-domain next allowed request time
- `_global_next_allowed_time: float` — global next allowed request time
- `_lock: asyncio.Lock` — protects time state

### 3.6 RobotsParser

**File:** [`src/models/robots_parser.py:11`](src/models/robots_parser.py:11)

Parses and caches `robots.txt` rules per domain. Supports `User-agent`, `Disallow`, `Allow`, and `Crawl-delay` directives.

**Constructor parameters:**
- `user_agent: str = "*"` — user agent string for matching rules
- `request_timeout: int = 10` — HTTP request timeout in seconds

**Methods:**
- `async fetch_robots(base_url: str) -> dict` — fetches and parses `robots.txt`; caches result per domain; returns `{"rules": list, "crawl_delay": float | None}`
- `def can_fetch(url: str, user_agent: str = "*") -> bool` — checks whether a URL is allowed by cached robots.txt rules; defaults to `True` if domain not yet fetched
- `def get_crawl_delay_for_domain(domain: str) -> float | None` — returns the crawl delay for a domain from cached rules
- `async close() -> None` — closes the aiohttp session

**Internal state:**
- `_cache: dict[str, dict]` — domain -> parsed robots.txt rules and crawl delay
- `_locks: dict[str, asyncio.Lock]` — per-domain locks for concurrent fetch protection
- `_session: aiohttp.ClientSession | None` — lazily created HTTP session

### 3.7 Exception Hierarchy

**File:** [`src/exceptions.py:1`](src/exceptions.py:1)

- `CrawlerError(Exception)` — base exception for all crawler errors
- `NetworkError(CrawlerError)` — network errors (wraps `aiohttp.ClientError`)
- `CrawlerTimeoutError(CrawlerError)` — request timeouts (wraps `asyncio.TimeoutError`)
- `HttpError(CrawlerError)` — HTTP errors (wraps `aiohttp.ClientResponseError`)

### 3.8 Logger

**File:** [`src/logger.py:1`](src/logger.py:1)

Configures logging with `logging.basicConfig` at INFO level. Provides:
- `crawler_logger` — logger named `"crawler"`
- `parser_logger` — logger named `"html_parser"`

### 3.9 Utilities

**File:** [`src/utilis.py:1`](src/utilis.py:1)

- `def display_progress(processed, queue_size, error_count, start_time) -> None` — prints real-time progress (processed count, queue size, error count, speed in pages/s)
- `def display_summary(processed, start_time) -> None` — prints final summary (total processed, elapsed time, average speed)

---

## 4. Component Responsibilities

| Component | Responsibility | Status |
|-----------|---------------|--------|
| `AsyncCrawler` | HTTP session management, URL fetching, rate limiting integration, robots.txt integration, crawl orchestration, state tracking | Implemented (Days 1–4) |
| `CrawlerQueue` | Priority-based URL queue, depth tracking, duplicate prevention, statistics | Implemented (Day 3) |
| `SemaphoreManager` | Global and per-domain concurrency control via semaphores | Implemented (Day 3) |
| `HTMLParser` | HTML parsing, link extraction, text/metadata/images/headings/tables/lists extraction | Implemented (Day 2) |
| `RateLimiter` | Request rate limiting (per-domain or global) | Implemented (Day 4) |
| `RobotsParser` | robots.txt fetching, parsing, caching, access checking, crawl delay | Implemented (Day 4) |
| `CrawlerError` hierarchy | Custom exception types for network, timeout, and HTTP errors | Implemented (Day 1) |
| `logger` | Structured logging for crawler and parser events | Implemented (Day 1) |
| `utilis` | Progress display and summary output | Implemented (Day 3) |
| `main.py` | Demonstration script showing sequential/parallel download, HTML parsing, and crawling | Implemented (Days 1–3) |

---

## 5. Component Interactions

```
main.py
  │
  ├─ creates ──> AsyncCrawler
  │              │
  │              ├─ uses ──> HTMLParser (parse_html)
  │              │
  │              ├─ creates (optional) ──> RateLimiter
  │              │
  │              ├─ creates (optional, lazy) ──> RobotsParser
  │              │
  │              └─ crawl() creates ──> CrawlerQueue
  │                                     │
  │                                     └─ used by ──> worker tasks
  │                                               │
  │                                               ├─ calls ──> AsyncCrawler.fetch_and_parse()
  │                                               │         │
  │                                               │         ├─ calls ──> AsyncCrawler.fetch_url()
  │                                               │         │         │
  │                                               │         │         ├─ uses ──> RateLimiter.acquire() (if configured)
  │                                               │         │         └─ uses ──> aiohttp.ClientSession
  │                                               │         │
  │                                               │         └─ uses ──> HTMLParser.parse_html()
  │                                               │
  │                                               ├─ checks ──> RobotsParser.can_fetch() (if respect_robots)
  │                                               │
  │                                               ├─ adds new URLs ──> CrawlerQueue.add_url()
  │                                               │
  │                                               └─ uses ──> SemaphoreManager.acquire/release()
  │
  └─ uses ──> utilis.display_progress / display_summary
```

**Key interactions:**
1. `AsyncCrawler.fetch_url()` acquires the semaphore, then optionally acquires the rate limiter, then makes the HTTP request via `aiohttp.ClientSession`
2. `AsyncCrawler.crawl()` creates a `CrawlerQueue` and `SemaphoreManager`, then spawns `max_concurrent` worker tasks
3. Each worker acquires a domain semaphore, checks `robots.txt` (if enabled), calls `fetch_and_parse()`, then adds discovered links back to the queue
4. `HTMLParser.parse_html()` runs BeautifulSoup in a thread executor to avoid blocking the event loop
5. `RobotsParser.fetch_robots()` uses its own `aiohttp.ClientSession` (separate from `AsyncCrawler`'s session)

---

## 6. Data Flow

### 6.1 Single URL Download (fetch_url)

1. Caller invokes `AsyncCrawler.fetch_url(url)`
2. Method acquires `self._semaphore` (global concurrency limit)
3. If `self._rate_limiter` is configured, calls `await self._rate_limiter.acquire(domain)`
4. Gets or creates `aiohttp.ClientSession` via `_get_session()`
5. Makes `session.get(url)` with timeout and SSL context
6. On success: logs completion, returns response text
7. On `aiohttp.ClientResponseError`: wraps in `HttpError`, logs, re-raises
8. On `asyncio.TimeoutError`: wraps in `CrawlerTimeoutError`, logs, re-raises
9. On `aiohttp.ClientError`: wraps in `NetworkError`, logs, re-raises
10. Releases semaphore

### 6.2 Parallel Download (fetch_urls)

1. Caller invokes `AsyncCrawler.fetch_urls(urls)`
2. Creates a task for each URL via `self.fetch_url(url)`
3. Runs all tasks concurrently with `asyncio.gather(*tasks, return_exceptions=True)`
4. Filters out exceptions, returns dict of `{url: text}` for successful results only

### 6.3 Crawl (crawl)

1. Caller invokes `AsyncCrawler.crawl(start_urls, ...)`
2. Creates `CrawlerQueue` and adds all `start_urls` with priority 0, depth 0
3. Creates `SemaphoreManager` with `global_limit=max_concurrent`, `per_domain_limit=max_concurrent // 2`
4. If `respect_robots=True`, lazily creates `RobotsParser`
5. Spawns `max_concurrent` worker tasks
6. Each worker loop:
   a. Gets next URL from `queue.get_next()` (blocks if empty)
   b. Gets URL depth from queue
   c. Acquires `SemaphoreManager` for the URL's domain
   d. Skips if already in `self.visited_urls`
   e. If `respect_robots`: fetches `robots.txt`, checks `can_fetch()`, applies `crawl-delay` if present
   f. Adds URL to `self.visited_urls`
   g. Calls `self.fetch_and_parse(url)` → downloads + parses HTML
   h. Stores result in `self.processed_urls` and appends to results list (protected by `results_lock`)
   i. If depth < max_depth: extracts links from parsed result, filters by `_url_allowed()`, adds new URLs to queue with depth+1
   j. On any exception: records in `self.failed_urls`, calls `queue.mark_failed()`
   k. Releases `SemaphoreManager` for the domain
7. Main loop waits until `max_pages` results collected or queue is empty
8. Signals workers to stop via `queue.close()`, gathers all worker tasks
9. Calls `display_summary()`, returns results list

### 6.4 Fetch and Parse (fetch_and_parse)

1. Calls `self.fetch_url(url)` to download HTML
2. Calls `self._parser.parse_html(html, url)` to parse
3. Returns dict: `{"url": url, "title": parsed["metadata"]["title"], "text": parsed["text"], "links": parsed["links"], "metadata": parsed["metadata"]}`

---

## 7. External and Internal Dependencies

### 7.1 External Dependencies

| Package | Purpose | Used in |
|---------|---------|---------|
| `aiohttp` | Asynchronous HTTP client with connection pooling | `crawler.py`, `robots_parser.py` |
| `beautifulsoup4` | HTML parsing | `html_parser.py` |
| `asyncio` | Asynchronous programming (standard library) | All modules |
| `ssl` | SSL context configuration | `crawler.py` |
| `heapq` | Priority queue implementation | `crawler.py` (CrawlerQueue) |
| `urllib.parse` | URL parsing and joining | `crawler.py`, `html_parser.py`, `robots_parser.py` |
| `re` | Regular expressions for robots.txt path matching | `robots_parser.py` |
| `time` | Monotonic clock for rate limiting and progress | `rate_limiter.py`, `utilis.py`, `crawler.py` |
| `logging` | Structured logging | `logger.py`, `html_parser.py` |

### 7.2 Internal Dependencies

| Module | Imports From | Purpose |
|--------|-------------|---------|
| `src/models/crawler.py` | `src.exceptions`, `src.logger`, `src.utilis`, `src.models.html_parser`, `src.models.rate_limiter`, `src.models.robots_parser` | Exceptions, logging, progress display, HTML parsing, rate limiting, robots.txt |
| `src/models/html_parser.py` | `src.logger` | Parser-specific logging |
| `src/models/rate_limiter.py` | `src.logger` | Debug logging for rate limiter decisions |
| `src/models/robots_parser.py` | `src.exceptions`, `src.logger` | Exception wrapping, logging for robots.txt fetch |
| `src/main.py` | `src.logger`, `src.models` | Entry point demonstration |
| `src/models/__init__.py` | `src.models.crawler` | Exports `AsyncCrawler` |

---

## 8. Current Implementation Status

### Day 1 — Basic Asynchronous HTTP Client (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `AsyncCrawler` class with `max_concurrent` | Implemented | [`src/models/crawler.py:20-26`](src/models/crawler.py:20-26) |
| `fetch_url(url) -> str` | Implemented | [`src/models/crawler.py:66-88`](src/models/crawler.py:66-88) |
| `fetch_urls(urls) -> dict[str, str]` | Implemented | [`src/models/crawler.py:90-97`](src/models/crawler.py:90-97) |
| `close()` | Implemented | [`src/models/crawler.py:99-101`](src/models/crawler.py:99-101) |
| `aiohttp.ClientSession` with timeouts | Implemented | [`src/models/crawler.py:30-34, 54-64`](src/models/crawler.py:30-34) |
| Connection pooling (TCPConnector) | Implemented | [`src/models/crawler.py:56-59`](src/models/crawler.py:56-59) |
| Error handling (ClientError, TimeoutError, ClientResponseError) | Implemented | [`src/models/crawler.py:80-88`](src/models/crawler.py:80-88) |
| Custom exceptions (CrawlerTimeoutError, HttpError, NetworkError) | Implemented | [`src/exceptions.py:1-18`](src/exceptions.py:1-18) |
| Basic logging | Implemented | [`src/logger.py:1-9`](src/logger.py:1-9) |

### Day 2 — HTML Parsing and Data Extraction (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `HTMLParser` class | Implemented | [`src/models/html_parser.py:14`](src/models/html_parser.py:14) |
| `parse_html(html, url) -> dict` | Implemented | [`src/models/html_parser.py:15-27`](src/models/html_parser.py:15-27) |
| `extract_links(soup, base_url)` | Implemented | [`src/models/html_parser.py:29-42`](src/models/html_parser.py:29-42) |
| `extract_text(soup, selector)` | Implemented | [`src/models/html_parser.py:44-52`](src/models/html_parser.py:44-52) |
| `extract_metadata(soup)` | Implemented | [`src/models/html_parser.py:54-80`](src/models/html_parser.py:54-80) |
| `fetch_and_parse(url)` integration | Implemented | [`src/models/crawler.py:104-113`](src/models/crawler.py:104-113) |
| Relative link conversion (urljoin) | Implemented | [`src/models/html_parser.py:37`](src/models/html_parser.py:37) |
| Additional extractors (images, headings, tables, lists) | Implemented | [`src/models/html_parser.py:82-139`](src/models/html_parser.py:82-139) |

### Day 3 — Managing Concurrency and Queues (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `CrawlerQueue` class | Implemented | [`src/models/crawler.py:286-337`](src/models/crawler.py:286-337) |
| `SemaphoreManager` class | Implemented | [`src/models/crawler.py:340-366`](src/models/crawler.py:340-366) |
| `crawl()` method with worker pool | Implemented | [`src/models/crawler.py:116-257`](src/models/crawler.py:116-257) |
| State management (visited_urls, failed_urls, processed_urls) | Implemented | [`src/models/crawler.py:40-42`](src/models/crawler.py:40-42) |
| Crawl depth control (max_depth) | Implemented | [`src/models/crawler.py:120, 204-219`](src/models/crawler.py:120, 204-219) |
| URL filtering (same_domain_only, exclude_patterns, include_patterns) | Implemented | [`src/models/crawler.py:260-280`](src/models/crawler.py:260-280) |
| Progress and statistics (display_progress, display_summary) | Implemented | [`src/utilis.py:1-35`](src/utilis.py:1-35) |

### Day 4 — Rate Limiting and Politeness Rules (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `RateLimiter` class | Implemented | [`src/models/rate_limiter.py:7-51`](src/models/rate_limiter.py:7-51) |
| Integration with `AsyncCrawler` | Implemented | [`src/models/crawler.py:52-57`, 132-133](src/models/crawler.py:52-57, 132-133) |
| `RobotsParser` class | Implemented | [`src/models/robots_parser.py:11-174`](src/models/robots_parser.py:11-174) |
| Robots.txt checking in `crawl()` | Implemented | [`src/models/crawler.py:359-389`](src/models/crawler.py:359-389) |
| User-Agent management | Implemented | [`src/models/crawler.py:58-68`](src/models/crawler.py:58-68) |
| Configurable delays (min_delay, jitter) | Implemented | [`src/models/crawler.py:81-82`, 165-197](src/models/crawler.py:81-82, 165-197) |
| Exponential backoff based on error count | Implemented | [`src/models/crawler.py:184-187`, 231-242](src/models/crawler.py:184-187, 231-242) |
| Crawl-delay from robots.txt enforcement | Implemented | [`src/models/crawler.py:146-155`, 372-384](src/models/crawler.py:146-155, 372-384) |
| Rate monitoring | Implemented | [`src/models/crawler.py:86-89`, 259-284](src/models/crawler.py:86-89, 259-284) |
| `get_monitoring_stats()` method | Implemented | [`src/models/crawler.py:259-284`](src/models/crawler.py:259-284) |

### Day 5 — Error Handling and Automatic Retries (Status: Not started)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `RetryStrategy` class | Not started | Not present in source code |
| Error classification (`TransientError`, `PermanentError`, `NetworkError`, `ParseError`) | Not started | Not present in source code |
| Integration with `AsyncCrawler` | Not started | Not present in source code |
| Circuit breaker (optional) | Not started | Not present in source code |
| Detailed error logging | Not started | Not present in source code |
| Error statistics | Not started | Not present in source code |
| Demonstration script | Not started | Not present in source code |
| Testing | Not started | No Day 5 tests in `test/test_main.py` |

---

## 9. Planned Components (Future Days)

Based on [`docs/requirements/DAY_05.md`](docs/requirements/DAY_05.md), the following components are planned for Day 5 (Error Handling and Automatic Retries):

| Planned Component | Description | File |
|-------------------|-------------|------|
| `RetryStrategy` class | Manages retries with exponential backoff; configurable `max_retries`, `backoff_factor`, `retry_on` error types | Not yet created |
| Error classification | `TransientError`, `PermanentError`, `NetworkError`, `ParseError` error types | Not yet created |
| Integration with `AsyncCrawler` | Automatic retries on fetch failure; logging of all attempts | Not yet implemented |
| Circuit breaker (optional) | Tracks error rate per domain; temporarily blocks high-error domains | Not yet implemented |
| Detailed error logging | Error type, URL, attempt number, time until next attempt, final result | Not yet implemented |
| Error statistics | Total errors by type, successful retries, average retry time, permanent error URLs | Not yet implemented |

Days 6 and 7 requirements are not available in the current documentation set.

---

## Notes

- This document describes only functionality verified in the source code. No classes, modules, functions, or dependencies have been invented.
- The `TECHNICAL_DECISIONS.md` file contains a log of technical decisions made during Days 1–4 implementation.
- Implementation details belonging to end-user documentation (e.g., how to run the crawler, example usage) are not included.
- The `crawl()` method in `AsyncCrawler` uses a polling loop (`while len(results) < max_pages` with `asyncio.sleep(0.1)`) rather than waiting on queue completion events, which is a characteristic of the current implementation.
- `RobotsParser` maintains its own `aiohttp.ClientSession` separate from `AsyncCrawler`'s session.
- `HTMLParser.parse_html()` offloads BeautifulSoup parsing to a thread executor to avoid blocking the asyncio event loop.