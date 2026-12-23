# System Architecture: Asynchronous Web Crawler

## 1. Project Overview

The Asynchronous Web Crawler is a modular Python application designed for high-performance, concurrent web page downloading and data extraction. The project is built using `asyncio` and `aiohttp` for all network operations, with `BeautifulSoup4` for HTML parsing.

**Goal:** Develop a crawler that can efficiently collect data from many web pages in parallel, handle errors, follow crawling etiquette (rate limiting, robots.txt), and save results.

**Technology stack (verified in source code):**
- `asyncio` — core asynchronous programming library
- `aiohttp` — asynchronous HTTP client with connection pooling
- `beautifulsoup4` — HTML parsing
- `pytest` — testing framework

**Project status:** Days 1–6 fully implemented. Day 6 (Data Storage and File Operations) adds `DataStorage` abstract base class, `JSONStorage` (JSONL with buffering), `CSVStorage` (auto-header with buffering), `PostgreSQLStorage` (asyncpg connection pool with batch inserts), and integration with `AsyncCrawler` for automatic saving after each page is processed. Day 5 (Error Handling and Automatic Retries) adds `RetryStrategy`, `CircuitBreaker`, `HttpClient` with status-code-aware error classification, extended exception hierarchy (`TransientError`, `PermanentError`, `ParseError`, `CircuitBreakerOpenError`), detailed error logging via `error_logger`, and error statistics tracking. Day 4 includes complete RateLimiter and RobotsParser integration with rate monitoring, user-agent management, configurable delays, and exponential backoff.

---

## 2. Actual Project Structure

```
d:/Git/crawler/
├── src/
│   ├── __init__.py              # Empty package marker
│   ├── main.py                  # Entry point; runs all day demos (Days 1–5)
│   ├── crawler.py               # AsyncCrawler class (Days 1–5)
│   ├── exceptions.py            # Custom exception hierarchy (Days 1, 5)
│   ├── logger.py                # Logging configuration (crawler_logger, parser_logger, error_logger)
│   ├── utilis.py                # Progress display utilities (display_progress, display_summary, url_allowed)
│   ├── engine/
│   │   ├── __init__.py          # Package marker
│   │   ├── crawler_queue.py     # CrawlerQueue (Day 3)
│   │   ├── crawl_engine.py      # CrawlEngine — extracted crawl loop (Days 3, 5)
│   │   └── semaphore_manager.py # SemaphoreManager (Day 3)
│   ├── http/
│   │   ├── __init__.py          # Package marker
│   │   ├── http_client.py       # HttpClient with status-code-aware errors + retry (Day 5)
│   │   ├── retry_strategy.py    # RetryStrategy with exponential backoff (Day 5)
│   │   └── circuit_breaker.py   # CircuitBreaker per-domain fault tolerance (Day 5)
│   ├── parsing/
│   │   ├── __init__.py          # Package marker
│   │   └── html_parser.py       # HTMLParser (Day 2)
│   └── politeness/
│       ├── __init__.py          # Package marker
│       ├── politeness_manager.py# PolitenessManager — encapsulates rate limiting, robots.txt, user-agent, delays (Day 4)
│       ├── rate_limiter.py      # RateLimiter (Day 4)
│       └── robots_parser.py     # RobotsParser (Day 4)
│   └── storage/
│       ├── __init__.py          # Package marker
│       ├── data_storage.py      # DataStorage abstract base class (Day 6)
│       ├── models.py            # CrawlResult TypedDict (Day 6)
│       ├── json_storage.py      # JSONStorage — JSONL async storage with buffering (Day 6)
│       ├── csv_storage.py       # CSVStorage — async CSV storage with auto-header (Day 6)
│       └── postgresql_storage.py# PostgreSQLStorage — asyncpg connection pool with batch inserts (Day 6)
├── demos/
│   ├── __init__.py              # Package marker
│   ├── day1_demo.py             # Day 1 demonstration
│   ├── day2_demo.py             # Day 2 demonstration
│   ├── day3_demo.py             # Day 3 demonstration
│   ├── day4_demo.py             # Day 4 demonstration
│   ├── day5_demo.py             # Day 5 demonstration (error handling, retries, circuit breaker)
│   └── day6_demo.py             # Day 6 demonstration (JSON and CSV storage)
├── test/
│   ├── __init__.py              # Empty package marker
│   ├── conftest.py              # Pytest fixtures (default_crawler, crawler_factory)
│   ├── mocks.py                 # Mock HTTP session/response for tests
│   ├── test_day1.py             # Tests for Day 1
│   ├── test_day2.py             # Tests for Day 2
│   ├── test_day3.py             # Tests for Day 3
│   ├── test_day4.py             # Tests for Day 4
│   ├── test_day5.py             # Tests for Day 5 (RetryStrategy, CircuitBreaker, AsyncCrawler integration)
│   └── test_day6.py             # Tests for Day 6 (JSONStorage, CSVStorage, PostgreSQLStorage, integration)
├── docs/
│   ├── requirements/            # Day-by-day requirements (DAY_01–DAY_07, OVERALL_ASSIGNMENT)
│   ├── AI_CONTEXT.md            # AI agent context and workflow rules
│   ├── TECHNICAL_DECISIONS.md   # Technical decisions log (Days 1–6)
│   └── SYSTEM_ARCHITECTURE.md   # This document
├── pyproject.toml               # Ruff, mypy, coverage configuration
├── requirements.txt             # Project dependencies (pytest, aiohttp, aiofiles, beautifulsoup4, asyncpg)
├── README.md                    # Minimal project README
├── crawl_results.json           # Output file from main.py demonstration
├── day4_demo_results.json       # Output file from day 4 demo
├── day5_error_report.json       # Error report from day 5 demo
├── day6_json.jsonl              # Output file from day 6 demo (JSON storage)
├── day6_csv.csv                 # Output file from day 6 demo (CSV storage)
└── test_logs.txt                # Test execution logs
```

---

## 3. Core Components

### 3.1 AsyncCrawler

**File:** [`src/crawler.py:27`](src/crawler.py:27)

The central class of the crawler. Delegates HTTP fetching to `HttpClient`, crawl orchestration to `CrawlEngine`, parsing to `HTMLParser`, and politeness concerns to `PolitenessManager`. Manages state tracking (visited/failed/processed URLs), retry strategy, and circuit breaker integration.

**Constructor parameters:**
- `max_concurrent: int = 10` — maximum number of concurrent requests
- `requests_per_second: float | None = None` — rate limit (enables `RateLimiter` via `PolitenessManager` when not `None`)
- `per_domain: bool = True` — whether rate limiting is per-domain or global
- `respect_robots: bool = False` — whether to check `robots.txt` before crawling
- `user_agent: str = "*"` — User-Agent sent as the `User-Agent` header on every request
- `user_agents: list[str] | None = None` — optional list of agents for rotation
- `rotate_user_agent: bool = False` — whether to cycle through `user_agents` per request
- `min_delay: float = 0.0` — minimum delay between requests to the same domain
- `jitter: float = 0.0` — random jitter added to delays
- `retry_strategy: RetryStrategy | None = None` — optional retry strategy for automatic retries (Day 5)
- `circuit_breaker: CircuitBreaker | None = None` — optional per-domain circuit breaker (Day 5)

**Public methods:**
- `async fetch_url(url: str) -> str` — downloads a single page; applies politeness (rate limit, robots.txt, delays, user-agent); optionally wraps the request in a circuit breaker; delegates the actual HTTP call to `HttpClient.get()` which applies retry strategy for transient errors
- `async fetch_urls(urls: list[str]) -> dict[str, str]` — downloads multiple URLs in parallel using `asyncio.gather`; returns only successful results
- `async fetch_and_parse(url: str) -> dict` — downloads and parses a page; returns dict with `url`, `title`, `text`, `links`, `metadata`
- `async crawl(start_urls, max_pages=100, max_depth=3, same_domain_only=False, exclude_patterns=None, include_patterns=None, respect_robots=False) -> list[dict]` — delegates to `CrawlEngine.run()` for the full crawl loop with worker pool, queue, depth control, URL filtering, robots.txt checking, and slot reservation for `max_pages`
- `async close() -> None` — closes the `HttpClient` session and `RobotsParser` session

**Public state attributes:**
- `visited_urls: set[str]` — set of already visited URLs
- `failed_urls: dict[str, str]` — mapping of failed URLs to error messages
- `processed_urls: dict[str, dict[str, Any]]` — mapping of processed URLs to their parsed results
- `http_client: HttpClient` — HTTP client instance (handles sessions, retries, error classification)
- `politeness: PolitenessManager` — politeness manager (rate limiting, robots.txt, user-agent, delays)
- `retry_strategy: RetryStrategy | None` — retry strategy (Day 5)
- `circuit_breaker: CircuitBreaker | None` — circuit breaker (Day 5)

**Private attributes:**
- `_semaphore: asyncio.Semaphore` — global concurrency limiter
- `_parser: HTMLParser` — HTML parser instance

**Rate monitoring state (day 4, task 7):** — tracked in `PolitenessManager`
- `_request_count: int` — total successful requests made
- `_request_times: list[float]` — timestamps of successful requests (capped at 1000)
- `_delay_samples: list[float]` — inter-request delay samples (capped at 1000)
- `_robots_blocked_count: int` — number of URLs blocked by robots.txt

**Additional public methods:**
- `get_monitoring_stats() -> dict` — returns politeness monitoring stats merged with retry strategy stats (`{"request_count", "request_rate_per_second", "average_delay_seconds", "robots_blocked_count"}` plus retry stats when `retry_strategy` is configured)

### 3.2 CrawlerQueue

**File:** [`src/engine/crawler_queue.py:8`](src/engine/crawler_queue.py:8)

Priority-based URL queue for managing the crawl frontier.

**Methods:**
- `add_url(url: str, priority: int = 0, depth: int = 0) -> None` — adds a URL to the queue; skips if already in queue or already processed
- `get_url_depth(url: str) -> int` — returns the recorded depth for a URL
- `async get_next() -> str | None` — retrieves the next URL by priority (lowest first); blocks on event if queue is empty; returns `None` when closed
- `mark_processed(url: str) -> None` — marks a URL as processed
- `mark_failed(url: str, error: str) -> None` — records a URL as failed with an error message
- `get_stats() -> dict` — returns `{"queued": int, "processed": int, "failed": int}`
- `close() -> None` — signals the queue to stop; wakes waiting consumers
- `task_done() -> None` — marks one retrieved task as done (used with `join()`)
- `async join() -> None` — blocks until all items in the queue have been processed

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
- `_unfinished_tasks: int` — count of tasks not yet marked done
- `_all_done: asyncio.Event` — signaled when all tasks are done

### 3.3 SemaphoreManager

**File:** [`src/engine/semaphore_manager.py:7`](src/engine/semaphore_manager.py:7)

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

### 3.4 CrawlEngine

**File:** [`src/engine/crawl_engine.py:18`](src/engine/crawl_engine.py:18)

Executes the crawl loop, decoupled from `AsyncCrawler`. Holds all state and logic needed to run a breadth-first crawl with depth limits, concurrency control, politeness rules, and `max_pages` slot reservation. `AsyncCrawler` only delegates to this engine.

**Constructor parameters:**
- `crawler: AsyncCrawler` — the crawler instance to delegate fetch/parse calls to

**Public methods:**
- `async run(start_urls, max_pages=100, max_depth=3, same_domain_only=False, exclude_patterns=None, include_patterns=None, respect_robots=False) -> list[dict]` — runs the crawl loop and returns collected results

**Key behaviors (Day 5 enhancement):**
- Slot reservation: before processing each URL, a worker atomically reserves a result slot via `asyncio.Condition`; this prevents exceeding `max_pages` under concurrent access
- Workers release reserved slots when a URL fails to produce a result, allowing other workers to proceed
- Crawl stopping event wakes all waiting workers when `max_pages` is reached
- Robots parser is lazily created when `respect_robots=True`


### 3.5 HTMLParser

**File:** [`src/parsing/html_parser.py:15`](src/parsing/html_parser.py:15)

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

### 3.6 RateLimiter

**File:** [`src/politeness/rate_limiter.py:10`](src/politeness/rate_limiter.py:10)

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

### 3.7 RobotsParser

**File:** [`src/politeness/robots_parser.py:15`](src/politeness/robots_parser.py:15)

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

### 3.8 Exception Hierarchy

**File:** [`src/exceptions.py:1`](src/exceptions.py:1)

- `CrawlerError(Exception)` — base exception for all crawler errors
- `NetworkError(CrawlerError)` — network errors (wraps `aiohttp.ClientError`)
- `CrawlerTimeoutError(TransientError)` — request timeouts (wraps `asyncio.TimeoutError`); treated as transient/retryable (Day 5)
- `HttpError(CrawlerError)` — HTTP errors (wraps `aiohttp.ClientResponseError`)
- `TransientError(HttpError)` — temporary error that may succeed on retry (timeouts, 503, 429) (Day 5)
- `PermanentError(HttpError)` — permanent error that should not be retried (404, 403, 401) (Day 5)
- `ParseError(CrawlerError)` — error raised when parsing response content fails (Day 5)
- `CircuitBreakerOpenError(CrawlerError)` — raised when a request is rejected because the circuit breaker is open (Day 5)

### 3.9 Logger

**File:** [`src/logger.py:1`](src/logger.py:1)

Configures logging with `logging.basicConfig` at INFO level. Provides:
- `crawler_logger` — logger named `"crawler"`
- `parser_logger` — logger named `"html_parser"`
- `error_logger` — logger named `"crawler.errors"` (Day 5; used for detailed error logging by `RetryStrategy`)

### 3.10 Utilities

**File:** [`src/utilis.py:1`](src/utilis.py:1)

- `def display_progress(processed, queue_size, error_count, start_time) -> None` — prints real-time progress (processed count, queue size, error count, speed in pages/s)
- `def display_summary(processed, start_time) -> None` — prints final summary (total processed, elapsed time, average speed)
- `def url_allowed(url, start_domain, same_domain_only, exclude_patterns, include_patterns) -> bool` — checks whether a URL passes domain/pattern filtering

### 3.11 Storage Components

**Files:** [`src/storage/data_storage.py:1`](src/storage/data_storage.py:1), [`src/storage/models.py:1`](src/storage/models.py:1), [`src/storage/json_storage.py:11`](src/storage/json_storage.py:11), [`src/storage/csv_storage.py:12`](src/storage/csv_storage.py:12), [`src/storage/postgresql_storage.py:10`](src/storage/postgresql_storage.py:10)

- `DataStorage` — abstract base class with `async save(data: dict)` and `async close()` methods; defines the interface for all storage backends (Day 6)
- `CrawlResult` — `TypedDict` with fields: `url`, `title`, `text`, `links`, `metadata`, `crawled_at`, `status_code`, `content_type` (Day 6)
- `JSONStorage` — asynchronous JSONL storage using `aiofiles`; buffers records in memory and flushes when buffer reaches `flush_size` or on `close()`/`flush()` (Day 6)
- `CSVStorage` — asynchronous CSV storage with auto-detected headers, `aiofiles` for async I/O, and proper escaping via `csv.DictWriter` (Day 6)
- `PostgreSQLStorage` — asynchronous PostgreSQL storage using `asyncpg` connection pool; `init_db()` creates table with indexes on `url` and `crawled_at`; batch inserts via `executemany` (Day 6)

---

## 4. Component Responsibilities

| Component | Responsibility | Status |
|-----------|---------------|--------|
| `AsyncCrawler` | HTTP session management (via HttpClient), URL fetching, politeness integration, crawl orchestration delegation, state tracking, retry strategy & circuit breaker integration, storage integration | Implemented (Days 1–6) |
| `CrawlEngine` | Crawl loop execution: worker pool, queue management, depth control, URL filtering, robots.txt checking, max_pages slot reservation, storage save integration | Implemented (Days 3, 5, 6) |
| `CrawlerQueue` | Priority-based URL queue, depth tracking, duplicate prevention, statistics | Implemented (Day 3) |
| `SemaphoreManager` | Global and per-domain concurrency control via semaphores | Implemented (Day 3) |
| `HTMLParser` | HTML parsing, link extraction, text/metadata/images/headings/tables/lists extraction | Implemented (Day 2) |
| `HttpClient` | Async HTTP client with status-code-aware error classification, connection pooling, optional retry with exponential backoff | Implemented (Day 5) |
| `RetryStrategy` | Retry management with exponential backoff, per-type configuration, error/statistics tracking | Implemented (Day 5) |
| `CircuitBreaker` | Per-domain fault tolerance: tracks error rates, blocks failing domains, automatic recovery | Implemented (Day 5) |
| `PolitenessManager` | Encapsulates rate limiting, robots.txt, user-agent rotation, crawl-delay, min_delay, jitter, exponential backoff, monitoring | Implemented (Day 4) |
| `RateLimiter` | Request rate limiting (per-domain or global) | Implemented (Day 4) |
| `RobotsParser` | robots.txt fetching, parsing, caching, access checking, crawl delay | Implemented (Day 4) |
| `CrawlerError` hierarchy | Custom exception types: base, network, timeout, HTTP, transient, permanent, parse, circuit breaker open | Implemented (Days 1, 5) |
| `logger` | Structured logging: crawler, parser, and error loggers | Implemented (Days 1, 5) |
| `utilis` | Progress display, summary output, URL filtering | Implemented (Day 3) |
| `DataStorage` | Abstract base class for asynchronous data storage (JSON, CSV, database) | Implemented (Day 6) |
| `JSONStorage` | JSONL async storage with buffering and aiofiles | Implemented (Day 6) |
| `CSVStorage` | Async CSV storage with auto-header and buffering | Implemented (Day 6) |
| `PostgreSQLStorage` | Async PostgreSQL storage with connection pool and batch inserts | Implemented (Day 6) |
| `main.py` | Demonstration script running all day demos (Days 1–6) | Implemented (Days 1–6) |
| `demos/day1_demo.py` through `demos/day6_demo.py` | Per-day demonstration scripts | Implemented (Days 1–6) |

---

## 5. Component Interactions

```
main.py
  │
  ├─ creates ──> AsyncCrawler
  │              │
  │              ├─ uses ──> HttpClient (GET with retry)  (Day 5)
  │              │              │
  │              │              └─ uses ──> RetryStrategy (optional)  (Day 5)
  │              │
  │              ├─ uses ──> HTMLParser (parse_html)
  │              │
  │              ├─ uses ──> PolitenessManager
  │              │         ├─ uses ──> RateLimiter.acquire() (if configured)
  │              │         ├─ uses ──> RobotsParser (fetch_robots, can_fetch)
  │              │         └─ manages user-agent, delays, error counting
  │              │
  │              ├─ uses (optional) ──> CircuitBreaker  (Day 5)
  │              │
  │              └─ crawl() delegates ──> CrawlEngine
  │                                     │
  │                                     ├─ creates ──> CrawlerQueue
  │                                     ├─ creates ──> SemaphoreManager
  │                                     ├─ spawns ──> worker tasks
  │                                     │         │
  │                                     │         ├─ acquires SemaphoreManager (global + per-domain)
  │                                     │         ├─ reserves result slot (max_pages guard, Day 5)
  │                                     │         ├─ calls AsyncCrawler.fetch_and_parse(url)
  │                                     │         │         ├─ calls AsyncCrawler.fetch_url(url)
  │                                     │         │         │         ├─ PolitenessManager.get_user_agent()
  │                                     │         │         │         ├─ PolitenessManager.acquire_rate_limit(domain)
  │                                     │         │         │         ├─ PolitenessManager.check_robots_and_apply_crawl_delay()
  │                                     │         │         │         ├─ PolitenessManager.apply_delays(domain)
  │                                     │         │         │         ├─ CircuitBreaker.call(domain, request)  (if configured, Day 5)
  │                                     │         │         │         └─ HttpClient.get(url)  (with retry, Day 5)
  │                                     │         │         └─ HTMLParser.parse_html(html, url)
  │                                     │         │
  │                                     │         ├─ stores result in AsyncCrawler.processed_urls
  │                                     │         ├─ adds new URLs ──> CrawlerQueue.add_url()
  │                                     │         └─ releases SemaphoreManager + result slot
  │                                     │
  │                                     └─ waits for max_pages or queue empty
  │
  └─ uses ──> utilis.display_progress / display_summary
```

**Key interactions:**
1. `AsyncCrawler.fetch_url()` acquires the semaphore, applies politeness (user-agent, rate limit, robots.txt, delays), optionally wraps the request in a circuit breaker, then delegates the HTTP call to `HttpClient.get()` which applies retry strategy for transient errors
2. `AsyncCrawler.crawl()` delegates to `CrawlEngine.run()`, which creates `CrawlerQueue` and `SemaphoreManager`, then spawns worker tasks
3. Each worker acquires a domain semaphore, reserves a result slot (max_pages guard), calls `fetch_and_parse()`, then adds discovered links back to the queue
4. `HTMLParser.parse_html()` runs BeautifulSoup in a thread executor to avoid blocking the event loop
5. `HttpClient.get_session()` lazily creates an `aiohttp.ClientSession` with `TCPConnector` connection pooling; `HttpClient` classifies HTTP status codes into `TransientError`, `PermanentError`, or `HttpError`
6. `RobotsParser.fetch_robots()` uses its own `aiohttp.ClientSession` (separate from `AsyncCrawler`'s `HttpClient` session)
7. `CircuitBreaker.call()` tracks per-domain success/failure and rejects requests when the circuit is OPEN
8. `RetryStrategy.execute_with_retry()` wraps the HTTP request callable, retrying transient errors with exponential backoff and increasing timeouts on each attempt

---

## 6. Data Flow

### 6.1 Single URL Download (fetch_url)

1. Caller invokes `AsyncCrawler.fetch_url(url)`
2. Method acquires `self._semaphore` (global concurrency limit)
3. Gets user agent via `self.politeness.get_user_agent()`
4. Applies rate limiting via `self.politeness.acquire_rate_limit(domain)`
5. Checks robots.txt via `self.politeness.check_robots_and_apply_crawl_delay()`; raises `PermissionError` if blocked
6. Applies configurable delays via `self.politeness.apply_delays(domain)` (min_delay, jitter, exponential backoff from error count)
7. Records inter-request delay timing via `self.politeness.record_timing(domain)`
8. If `self.circuit_breaker` is configured, wraps the request in `self.circuit_breaker.call(domain, request)`; otherwise calls `request()` directly
9. `request()` delegates to `self.http_client.get(url, headers={...})` which:
   - Lazily creates/reuses `aiohttp.ClientSession`
   - If `retry_strategy` is configured, executes via `retry_strategy.execute_with_retry()` with exponential backoff
   - Classifies HTTP status codes: 429/500/503 → `TransientError`, 401/403/404 → `PermanentError`, other 4xx/5xx → `HttpError`
   - Increases timeout on each retry attempt
10. On success: logs completion, resets domain error count, records request for monitoring, returns response text
11. On `HttpError`/`CrawlerTimeoutError`/`NetworkError`: increments domain error count, re-raises
12. On `CircuitBreakerOpenError`: re-raises without incrementing error count
13. Releases semaphore

### 6.2 Parallel Download (fetch_urls)

1. Caller invokes `AsyncCrawler.fetch_urls(urls)`
2. Creates a task for each URL via `self.fetch_url(url)`
3. Runs all tasks concurrently with `asyncio.gather(*tasks, return_exceptions=True)`
4. Filters out exceptions, returns dict of `{url: text}` for successful results only

### 6.3 Crawl (crawl)

1. Caller invokes `AsyncCrawler.crawl(start_urls, ...)`
2. Delegates to `CrawlEngine.run()`
3. `CrawlEngine` creates `CrawlerQueue` and adds all `start_urls` with priority 0, depth 0
4. Creates `SemaphoreManager` with `global_limit=max_concurrent`, `per_domain_limit=max(1, max_concurrent // 2)`
5. If `respect_robots=True`, lazily creates `RobotsParser`
6. Spawns `max_concurrent` worker tasks
7. Each worker loop:
   a. Gets next URL from `queue.get_next()` (blocks if empty)
   b. If `max_pages` reached or crawl stopping, skips
   c. Reserves a result slot via `_reserve_slot()` (atomic check via `asyncio.Condition`); returns if no slot available
   d. Acquires `SemaphoreManager` for the URL's domain
   e. Gets URL depth from queue
   f. Calls `self._crawler.fetch_and_parse(url)` → downloads + parses HTML
   g. On success: stores result in `self._crawler.processed_urls`, appends to results list (protected by `results_lock`), consumes reserved slot
   h. If depth < max_depth and `max_pages` not reached: extracts links, filters by `url_allowed()`, adds new URLs to queue with depth+1
   i. On any exception: records in `self._crawler.failed_urls`, calls `queue.mark_failed()`, releases reserved slot
   j. Releases `SemaphoreManager` for the domain
   k. Calls `queue.task_done()`
8. Main loop waits until `max_pages` results collected or queue is empty (using `queue.join()` with timeout polling)
9. Signals workers to stop via `crawl_stopping` event and `queue.close()`, gathers all worker tasks
10. Calls `display_summary()`, returns results list

### 6.4 Fetch and Parse (fetch_and_parse)

1. Calls `self.fetch_url(url)` to download HTML (with politeness, circuit breaker, retry)
2. Calls `self._parser.parse_html(html, url)` to parse
3. Returns dict: `{"url": url, "title": parsed["metadata"]["title"], "text": parsed["text"], "links": parsed["links"], "metadata": parsed["metadata"]}`

---

## 7. External and Internal Dependencies

### 7.1 External Dependencies

| Package | Purpose | Used in |
|---------|---------|---------|
| `aiohttp` | Asynchronous HTTP client with connection pooling | `http/http_client.py`, `politeness/robots_parser.py` |
| `beautifulsoup4` | HTML parsing | `parsing/html_parser.py` |
| `asyncio` | Asynchronous programming (standard library) | All modules |
| `ssl` | SSL context configuration | `crawler.py`, `http/http_client.py` |
| `heapq` | Priority queue implementation | `engine/crawler_queue.py` |
| `urllib.parse` | URL parsing and joining | `crawler.py`, `parsing/html_parser.py`, `politeness/robots_parser.py`, `utilis.py` |
| `re` | Regular expressions for robots.txt path matching | `politeness/robots_parser.py` |
| `time` | Monotonic clock for rate limiting, circuit breaker, and progress | `politeness/rate_limiter.py`, `politeness/politeness_manager.py`, `http/circuit_breaker.py`, `utilis.py`, `engine/crawl_engine.py` |
| `logging` | Structured logging | `logger.py`, `parsing/html_parser.py`, `http/http_client.py`, `http/retry_strategy.py`, `http/circuit_breaker.py`, `politeness/politeness_manager.py` |
| `dataclasses` | `RetryStats` data class | `http/retry_strategy.py` |
| `enum` | `CircuitState` enumeration | `http/circuit_breaker.py` |
| `random` | Jitter generation | `politeness/politeness_manager.py` |

### 7.2 Internal Dependencies

| Module | Imports From | Purpose |
|--------|-------------|---------|
| `src/crawler.py` | `src.engine.crawl_engine`, `src.exceptions`, `src.http.circuit_breaker`, `src.http.http_client`, `src.http.retry_strategy`, `src.logger`, `src.parsing.html_parser`, `src.politeness.politeness_manager`, `src.politeness.rate_limiter`, `src.politeness.robots_parser` | Crawler orchestration, HTTP client, exceptions, logging, HTML parsing, politeness, retry, circuit breaker |
| `src/engine/crawl_engine.py` | `src.engine.crawler_queue`, `src.engine.semaphore_manager`, `src.logger`, `src.utilis` | Crawl loop, queue, semaphore, progress display, URL filtering |
| `src/engine/crawler_queue.py` | (stdlib only: `asyncio`, `heapq`) | Priority queue data structure |
| `src/engine/semaphore_manager.py` | (stdlib only: `asyncio`) | Concurrency control via semaphores |
| `src/http/http_client.py` | `src.exceptions`, `src.logger`, `src.http.retry_strategy` | HTTP client with error classification and retry |
| `src/http/retry_strategy.py` | `src.exceptions`, `src.logger` | Retry logic with exponential backoff and statistics |
| `src/http/circuit_breaker.py` | `src.exceptions`, `src.logger` | Per-domain circuit breaker |
| `src/parsing/html_parser.py` | `src.logger` | HTML parsing |
| `src/politeness/politeness_manager.py` | `src.logger`, `src.politeness.rate_limiter`, `src.politeness.robots_parser` | Politeness orchestration |
| `src/politeness/rate_limiter.py` | `src.logger` | Rate limiting |
| `src/politeness/robots_parser.py` | `src.exceptions`, `src.logger` | Robots.txt parsing |
| `src/main.py` | `demos` (day1_demo through day5_demo) | Entry point running all demos |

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
| `RateLimiter` class | Implemented | [`src/politeness/rate_limiter.py:10-51`](src/politeness/rate_limiter.py:10-51) |
| Integration with `AsyncCrawler` via `PolitenessManager` | Implemented | [`src/crawler.py:59-71`](src/crawler.py:59-71) |
| `RobotsParser` class | Implemented | [`src/politeness/robots_parser.py:15-174`](src/politeness/robots_parser.py:15-174) |
| Robots.txt checking in `fetch_url()` | Implemented | [`src/crawler.py:90-97`](src/crawler.py:90-97) |
| User-Agent management | Implemented | [`src/politeness/politeness_manager.py:78-89`](src/politeness/politeness_manager.py:78-89) |
| Configurable delays (min_delay, jitter) | Implemented | [`src/politeness/politeness_manager.py:148-184`](src/politeness/politeness_manager.py:148-184) |
| Exponential backoff based on error count | Implemented | [`src/politeness/politeness_manager.py:171-174`](src/politeness/politeness_manager.py:171-174) |
| Crawl-delay from robots.txt enforcement | Implemented | [`src/politeness/politeness_manager.py:104-142`](src/politeness/politeness_manager.py:104-142) |
| Rate monitoring | Implemented | [`src/politeness/politeness_manager.py:203-270`](src/politeness/politeness_manager.py:203-270) |
| `get_monitoring_stats()` method | Implemented | [`src/politeness/politeness_manager.py:245-270`](src/politeness/politeness_manager.py:245-270) |
| `PolitenessManager` encapsulating all politeness concerns | Implemented | [`src/politeness/politeness_manager.py:14-71`](src/politeness/politeness_manager.py:14-71) |

### Day 5 — Error Handling and Automatic Retries (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `RetryStrategy` class | Implemented | [`src/http/retry_strategy.py:51-224`](src/http/retry_strategy.py:51-224) |
| Error classification (`TransientError`, `PermanentError`, `NetworkError`, `ParseError`) | Implemented | [`src/exceptions.py:16-33`](src/exceptions.py:16-33) |
| `CrawlerTimeoutError` inherits from `TransientError` (retryable) | Implemented | [`src/exceptions.py:21-23`](src/exceptions.py:21-23) |
| `CircuitBreakerOpenError` exception | Implemented | [`src/exceptions.py:36-38`](src/exceptions.py:36-38) |
| `HttpClient` with status-code-aware error classification | Implemented | [`src/http/http_client.py:29-191`](src/http/http_client.py:29-191) |
| Integration with `AsyncCrawler` (retry_strategy, circuit_breaker params) | Implemented | [`src/crawler.py:39-40, 75-76`](src/crawler.py:39-40, 75-76) |
| Automatic retries on fetch failure via `HttpClient` + `RetryStrategy` | Implemented | [`src/crawler.py:107-128`](src/crawler.py:107-128), [`src/http/http_client.py:116-170`](src/http/http_client.py:116-170) |
| Circuit breaker (optional) | Implemented | [`src/http/circuit_breaker.py:32-267`](src/http/circuit_breaker.py:32-267) |
| Detailed error logging via `error_logger` | Implemented | [`src/logger.py:10`](src/logger.py:10), [`src/http/retry_strategy.py:177-201`](src/http/retry_strategy.py:177-201) |
| Error statistics (`RetryStats`) | Implemented | [`src/http/retry_strategy.py:17-48`](src/http/retry_strategy.py:17-48) |
| `get_monitoring_stats()` includes retry stats | Implemented | [`src/crawler.py:204-208`](src/crawler.py:204-208) |
| Demonstration script (`demos/day5_demo.py`) | Implemented | [`demos/day5_demo.py`](demos/day5_demo.py) |
| Error report output (`day5_error_report.json`) | Implemented | Generated by `demos/day5_demo.py` |
| Testing | Implemented | [`test/test_day5.py`](test/test_day5.py) |
| `CrawlEngine` with slot reservation for `max_pages` | Implemented | [`src/engine/crawl_engine.py:18-235`](src/engine/crawl_engine.py:18-235) |

### Day 6 — Data Storage and File Operations (Status: Implemented)

| Requirement | Status | Evidence |
|-------------|--------|----------|
| `DataStorage` abstract base class | Implemented | [`src/storage/data_storage.py:1-28`](src/storage/data_storage.py:1-28) |
| `CrawlResult` TypedDict data structure | Implemented | [`src/storage/models.py:1-13`](src/storage/models.py:1-13) |
| `JSONStorage` class (JSONL, aiofiles, buffering) | Implemented | [`src/storage/json_storage.py:11-105`](src/storage/json_storage.py:11-105) |
| `CSVStorage` class (auto-header, aiofiles, buffering) | Implemented | [`src/storage/csv_storage.py:12-129`](src/storage/csv_storage.py:12-129) |
| `PostgreSQLStorage` class (asyncpg, connection pool, batch inserts) | Implemented | [`src/storage/postgresql_storage.py:10-182`](src/storage/postgresql_storage.py:10-182) |
| Storage integration with `AsyncCrawler` | Implemented | [`src/crawler.py:42, 80`](src/crawler.py:42, 80), [`src/crawler.py:154-158`](src/crawler.py:154-158) |
| Automatic saving after each page processed | Implemented | [`src/engine/crawl_engine.py:148-155`](src/engine/crawl_engine.py:148-155) |
| Storage error handling (fail-open with logging) | Implemented | [`src/storage/json_storage.py:71-76`](src/storage/json_storage.py:71-76), [`src/storage/csv_storage.py:69-74`](src/storage/csv_storage.py:69-74), [`src/storage/postgresql_storage.py:118-123, 159-167`](src/storage/postgresql_storage.py:118-123, 159-167), [`src/engine/crawl_engine.py:149-155`](src/engine/crawl_engine.py:149-155) |
| Demonstration script (`demos/day6_demo.py`) | Implemented | [`demos/day6_demo.py`](demos/day6_demo.py) |
| Testing | Implemented | [`test/test_day6.py`](test/test_day6.py) |

---

## 9. Planned Components (Future Days)

Day 7 requirements are available in [`docs/requirements/DAY_07.md`](docs/requirements/DAY_07.md) but are not yet implemented. Days 1–6 are fully implemented.

---

## Notes

- This document describes only functionality verified in the source code. No classes, modules, functions, or dependencies have been invented.
- The `TECHNICAL_DECISIONS.md` file contains a log of technical decisions made during Days 1–6 implementation.
- Implementation details belonging to end-user documentation (e.g., how to run the crawler, example usage) are not included.
- `AsyncCrawler.crawl()` delegates to `CrawlEngine.run()`, which uses an `asyncio.Condition`-based slot reservation system (rather than a simple polling loop) to enforce `max_pages` limits atomically under concurrent worker access.
- `RobotsParser` maintains its own `aiohttp.ClientSession` separate from `AsyncCrawler`'s `HttpClient` session.
- `HTMLParser.parse_html()` offloads BeautifulSoup parsing to a thread executor to avoid blocking the asyncio event loop.
- `HttpClient` lazily creates its `aiohttp.ClientSession` on first use and owns its lifecycle; `AsyncCrawler.close()` closes both the `HttpClient` session and the `RobotsParser` session.
- `AsyncCrawler.close()` also calls `storage.close()` to flush any buffered storage records.
- Storage errors are logged via `error_logger` and do not interrupt the crawl (fail-open behavior).