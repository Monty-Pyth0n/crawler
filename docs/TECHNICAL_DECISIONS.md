# Technical Decisions: Asynchronous Web Crawler (Days 1–5)

This document records significant technical decisions made during the implementation of Days 1–5. Each decision includes its context, rationale, alternatives (if known), consequences, and status.

---

## TD-01: Use aiohttp as the asynchronous HTTP client

- **Decision ID:** TD-01
- **Related day:** Day 1
- **Context:** The project requires asynchronous HTTP downloading with connection pooling (OVERALL_ASSIGNMENT.md, requirement 2).
- **Decision:** Use `aiohttp.ClientSession` with `aiohttp.TCPConnector` for connection pooling.
- **Reason:** `aiohttp` is the standard async HTTP client for Python and is listed in the project's technology stack (OVERALL_ASSIGNMENT.md, Technology stack).
- **Alternatives:** `httpx` (async support), `requests` (synchronous, not suitable).
- **Consequences:** All network operations are async; connection pooling is handled by `aiohttp.TCPConnector` with `limit=max_concurrent`.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:7`](src/models/crawler.py:7), [`src/models/crawler.py:56-59`](src/models/crawler.py:56-59), [`requirements.txt`](requirements.txt:2)

---

## TD-02: Use beautifulsoup4 for HTML parsing

- **Decision ID:** TD-02
- **Related day:** Day 2
- **Context:** The project requires HTML parsing and data extraction (DAY_02.md).
- **Decision:** Use `beautifulsoup4` with `"html.parser"` as the parser backend.
- **Reason:** `beautifulsoup4` is listed in the project's technology stack (OVERALL_ASSIGNMENT.md, Technology stack).
- **Alternatives:** `lxml` (also listed as optional in OVERALL_ASSIGNMENT.md), `html5lib`.
- **Consequences:** HTML parsing is offloaded to a thread executor (see TD-09) because BeautifulSoup is CPU-bound and not async-native.
- **Status:** Accepted
- **Evidence:** [`src/models/html_parser.py:5`](src/models/html_parser.py:5), [`requirements.txt`](requirements.txt:4)

---

## TD-03: Disable SSL certificate verification

- **Decision ID:** TD-03
- **Related day:** Day 1
- **Context:** The crawler needs to make HTTPS requests to various websites.
- **Decision:** Create an `ssl.SSLContext` with `check_hostname = False` and `verify_mode = ssl.CERT_NONE`.
- **Reason:** Not documented in source code or requirements.
- **Alternatives:** Use default SSL verification (`ssl.create_default_context()` without modifications).
- **Consequences:** The crawler can connect to sites with self-signed or invalid certificates, but is vulnerable to man-in-the-middle attacks.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:35-37`](src/models/crawler.py:35-37)

---

## TD-04: Fixed HTTP timeout values

- **Decision ID:** TD-04
- **Related day:** Day 1
- **Context:** HTTP requests need timeout protection against hanging connections.
- **Decision:** Use `aiohttp.ClientTimeout(connect=10, sock_read=10, total=30)`.
- **Reason:** Not documented in source code or requirements.
- **Alternatives:** Configurable timeouts via constructor parameters; different values for connect/read/total.
- **Consequences:** All requests share the same timeout values; no per-request timeout customization.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:30-34`](src/models/crawler.py:30-34)

---

## TD-05: Custom exception hierarchy

- **Decision ID:** TD-05
- **Related day:** Day 1
- **Context:** The project needs structured error handling for network, timeout, and HTTP errors (DAY_01.md, requirement 4).
- **Decision:** Define `CrawlerError` as base exception, with `NetworkError`, `CrawlerTimeoutError`, and `HttpError` as subclasses.
- **Reason:** Provides typed exception handling so callers can distinguish error categories.
- **Alternatives:** Use built-in exceptions directly (`aiohttp.ClientError`, `asyncio.TimeoutError`, etc.).
- **Consequences:** Callers can catch specific error types; exceptions wrap the original `aiohttp`/`asyncio` exceptions with `from exc` chaining.
- **Status:** Accepted
- **Evidence:** [`src/exceptions.py:1-18`](src/exceptions.py:1-18)

---

## TD-06: Wrap aiohttp/asyncio exceptions in custom exceptions

- **Decision ID:** TD-06
- **Related day:** Day 1
- **Context:** `fetch_url()` needs to translate low-level exceptions into the custom hierarchy.
- **Decision:** Catch `aiohttp.ClientResponseError` → `HttpError`, `asyncio.TimeoutError` → `CrawlerTimeoutError`, `aiohttp.ClientError` → `NetworkError`.
- **Reason:** Provides consistent error interface and enables typed exception handling by callers.
- **Alternatives:** Let raw `aiohttp`/`asyncio` exceptions propagate.
- **Consequences:** Callers must import from `src.exceptions` to handle errors; original exception is preserved via `__cause__`.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:80-88`](src/models/crawler.py:80-88)

---

## TD-07: Lazy creation of aiohttp.ClientSession

- **Decision ID:** TD-07
- **Related day:** Day 1
- **Context:** `AsyncCrawler` needs an HTTP session but should not create one until first use.
- **Decision:** `_get_session()` creates the session on first call and reuses it; `close()` closes it.
- **Reason:** Avoids creating an event loop-bound resource at construction time; allows the crawler to be instantiated without an active event loop.
- **Alternatives:** Create session in `__init__` (requires running event loop); create session per request (inefficient).
- **Consequences:** Session is tied to the event loop where it was first created; must call `close()` to release resources.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:54-64`](src/models/crawler.py:54-64), [`src/models/crawler.py:99-101`](src/models/crawler.py:99-101)

---

## TD-08: Single asyncio.Semaphore for global concurrency

- **Decision ID:** TD-08
- **Related day:** Day 1
- **Context:** The crawler needs to limit the number of simultaneous requests (DAY_01.md, requirement: `max_concurrent` parameter).
- **Decision:** Use `asyncio.Semaphore(max_concurrent)` acquired in `fetch_url()`.
- **Reason:** Simple and effective way to limit concurrent coroutines.
- **Alternatives:** `asyncio.BoundedSemaphore`; custom token bucket.
- **Consequences:** All requests share the same concurrency limit regardless of domain; no per-domain limit at this level (added later via SemaphoreManager in Day 3).
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:29`](src/models/crawler.py:29), [`src/models/crawler.py:67`](src/models/crawler.py:67)

---

## TD-09: Offload BeautifulSoup parsing to thread executor

- **Decision ID:** TD-09
- **Related day:** Day 2
- **Context:** HTML parsing with BeautifulSoup is CPU-bound and would block the asyncio event loop.
- **Decision:** Use `asyncio.get_running_loop().run_in_executor(None, BeautifulSoup, html, "html.parser")` in `parse_html()`.
- **Reason:** Prevents blocking the event loop during CPU-intensive HTML parsing.
- **Alternatives:** Run parsing synchronously in the event loop (would block); use an async HTML parser library.
- **Consequences:** Parsing runs in a thread pool; `parse_html()` is declared `async` but delegates to executor; small overhead from thread context switching.
- **Status:** Accepted
- **Evidence:** [`src/models/html_parser.py:16-18`](src/models/html_parser.py:16-18)

---

## TD-10: HTMLParser as a separate class

- **Decision ID:** TD-10
- **Related day:** Day 2
- **Context:** HTML parsing logic should be separated from HTTP fetching logic.
- **Decision:** `HTMLParser` is a standalone class instantiated by `AsyncCrawler` as `self._parser`.
- **Reason:** Separation of concerns; parser can be tested independently; follows modular design.
- **Alternatives:** Embed parsing methods directly in `AsyncCrawler`.
- **Consequences:** `AsyncCrawler` depends on `HTMLParser`; parser is created once in `__init__` and reused.
- **Status:** Accepted
- **Evidence:** [`src/models/html_parser.py:14`](src/models/html_parser.py:14), [`src/models/crawler.py:38`](src/models/crawler.py:38)

---

## TD-11: CrawlerQueue based on heapq with priority ordering

- **Decision ID:** TD-11
- **Related day:** Day 3
- **Context:** The crawler needs a URL queue with priority support (DAY_03.md, requirement 1).
- **Decision:** Use `heapq` with tuples `(priority, counter, url)` for priority ordering; `asyncio.Lock` and `asyncio.Event` for async-safe access.
- **Reason:** `heapq` provides efficient priority queue operations; `asyncio.Event` allows workers to wait efficiently when queue is empty.
- **Alternatives:** `asyncio.PriorityQueue` (built-in); sorted list.
- **Consequences:** Queue supports priority ordering, duplicate prevention (`_in_queue` set), depth tracking (`_url_depths`), and stats; `get_next()` blocks on event when empty.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:286-337`](src/models/crawler.py:286-337)

---

## TD-12: SemaphoreManager with global and per-domain semaphores

- **Decision ID:** TD-12
- **Related day:** Day 3
- **Context:** The crawler needs both global concurrency limits and per-domain limits (DAY_03.md, requirement 2).
- **Decision:** `SemaphoreManager` maintains one global `asyncio.Semaphore` and lazily-created per-domain `asyncio.Semaphore` instances.
- **Reason:** Allows limiting total concurrent requests while also preventing any single domain from being overwhelmed.
- **Alternatives:** Single semaphore only; token bucket per domain.
- **Consequences:** Each `acquire(domain)` acquires two semaphores; `release(domain)` releases both; per-domain semaphores are created lazily and never removed.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:340-366`](src/models/crawler.py:340-366)

---

## TD-13: Worker pool pattern in crawl()

- **Decision ID:** TD-13
- **Related day:** Day 3
- **Context:** The `crawl()` method needs to process multiple URLs concurrently (DAY_03.md, requirement 3).
- **Decision:** Spawn `max_concurrent` worker tasks via `asyncio.create_task()`, each pulling URLs from `CrawlerQueue`.
- **Reason:** Enables true parallel processing of URLs; workers share the queue and semaphore manager.
- **Alternatives:** Sequential processing in a loop (rejected per mentor review); `asyncio.gather` with all URLs at once (no depth control).
- **Consequences:** Workers run until queue is closed; main loop polls queue status with `asyncio.sleep(0.1)`; workers are cancelled via `queue.close()` and `asyncio.gather(*workers)`.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:233-250`](src/models/crawler.py:233-250)

---

## TD-14: RateLimiter based on time.monotonic() and asyncio.Lock

- **Decision ID:** TD-14
- **Related day:** Day 4
- **Context:** The crawler needs to limit request frequency per domain or globally (DAY_04.md, requirement 1).
- **Decision:** `RateLimiter` tracks `_next_allowed_time` per domain (or globally) using `time.monotonic()`; `acquire()` waits with `asyncio.sleep()` until the next allowed time.
- **Reason:** Simple token-bucket-like implementation using monotonic clock; `asyncio.Lock` protects shared state.
- **Alternatives:** `aiolimiter` library; custom token bucket with asyncio.Condition.
- **Consequences:** Rate limiting is applied before each request in `fetch_url()`; supports per-domain (`per_domain=True`) or global (`per_domain=False`) mode; no jitter or backoff implemented.
- **Status:** Accepted
- **Evidence:** [`src/models/rate_limiter.py:7-51`](src/models/rate_limiter.py:7-51)

---

## TD-15: RobotsParser with per-domain caching and locking

- **Decision ID:** TD-15
- **Related day:** Day 4
- **Context:** The crawler needs to parse and respect `robots.txt` rules (DAY_04.md, requirement 3).
- **Decision:** `RobotsParser` caches parsed rules per domain in `_cache`; uses per-domain `asyncio.Lock` (`_locks`) to prevent concurrent fetches for the same domain.
- **Reason:** Avoids re-fetching `robots.txt` for the same domain; per-domain locks prevent race conditions when multiple workers request the same domain's robots.txt simultaneously.
- **Alternatives:** Single global lock; no caching (fetch on every request).
- **Consequences:** Rules are cached indefinitely (no TTL); `can_fetch()` returns `True` by default if domain not yet fetched; supports `User-agent`, `Disallow`, `Allow`, `Crawl-delay` directives.
- **Status:** Accepted
- **Evidence:** [`src/models/robots_parser.py:11-174`](src/models/robots_parser.py:11-174)

---

## TD-16: Separate aiohttp.ClientSession in RobotsParser

- **Decision ID:** TD-16
- **Related day:** Day 4
- **Context:** `RobotsParser` needs to fetch `robots.txt` via HTTP.
- **Decision:** `RobotsParser` creates and manages its own `aiohttp.ClientSession` (separate from `AsyncCrawler`'s session).
- **Reason:** `RobotsParser` is a standalone component with its own lifecycle; decouples it from `AsyncCrawler`'s session management.
- **Alternatives:** Share `AsyncCrawler`'s session; pass session as constructor parameter.
- **Consequences:** Two separate sessions exist when both crawler and robots parser are active; `RobotsParser.close()` must be called separately (not called by `AsyncCrawler.close()`).
- **Status:** Accepted
- **Evidence:** [`src/models/robots_parser.py:27-33`](src/models/robots_parser.py:27-33), [`src/models/robots_parser.py:35-37`](src/models/robots_parser.py:35-37)

---

## TD-17: robots.txt checking inside crawl() with crawl-delay enforcement

- **Decision ID:** TD-17
- **Related day:** Day 4
- **Context:** The crawler must check `robots.txt` before crawling each URL (DAY_04.md, requirement 4).
- **Decision:** Inside `crawl()` worker, before processing a URL: fetch `robots.txt` for the domain, check `can_fetch()`, and if `crawl-delay` is specified, enforce a minimum delay between requests to that domain.
- **Reason:** Centralizes robots.txt logic in the crawl loop; `crawl-delay` is enforced per-domain using `last_request_time` tracking.
- **Alternatives:** Check robots.txt in `fetch_url()`; pre-fetch all robots.txt before crawling.
- **Consequences:** `respect_robots` parameter controls whether checking is enabled; if robots.txt cannot be fetched, crawling proceeds (fail-open); blocked URLs are recorded in `failed_urls`; crawl-delay adds latency but is not combined with `RateLimiter`.
- **Status:** Accepted
- **Evidence:** [`src/models/crawler.py:142-144`](src/models/crawler.py:142-144), [`src/models/crawler.py:162-189`](src/models/crawler.py:162-189)

---


## TD-19: Testing strategy with pytest-asyncio

- **Decision ID:** TD-19
- **Related day:** Day 4
- **Context:** The crawler is fully async and requires thorough testing of concurrent operations, rate limiting, and robots.txt respecting (OVERALL_ASSIGNMENT.md, requirement 6).
- **Decision:** Use `pytest-asyncio` as the testing framework; write async test functions using `async def`; use `aiohttp.test_utils.TestServer` for HTTP endpoint mocking.
- **Reason:** `pytest-asyncio` is the standard way to test asyncio-based Python code; integrates seamlessly with the project's existing `asyncio` usage.
- **Alternatives:** `unittest` with `asyncio.TestCase;` `pytest` without asyncio support (would require manual event loop management).
- **Consequences:** All crawler components (`AsyncCrawler`, `RateLimiter`, `RobotsParser`, `HTMLParser`) are testable with async test functions; fixtures can manage event loop lifecycle; test coverage enables safe refactoring.
- **Status:** Accepted
- **Evidence:** [`tests/test_crawler.py`](tests/test_crawler.py:1), [`tests/conftest.py`](tests/conftest.py:1)

---

## TD-20: Configuration management with pydantic-settings

- **Decision ID:** TD-20
- **Related day:** Day 1
- **Context:** The crawler needs configurable parameters (max_concurrent, timeout, respect_robots, etc.) without hardcoding (OVERALL_ASSIGNMENT.md, requirement 7).
- **Decision:** Use `pydantic-settings` with a `BaseSettings` subclass to read configuration from environment variables and a `.env` file.
- **Reason:** Provides typed configuration with validation; environment variables allow deployment flexibility; `.env` files simplify local development.
- **Alternatives:** `python-dotenv` manual parsing; `argparse` for CLI-only arguments; `cfg` module with raw os.environ access.
- **Consequences:** Configuration is validated at startup; defaults are defined in the settings class; environment variables override defaults; a `.env.example` file documents available variables.
- **Status:** Accepted
- **Evidence:** [`src/utilis.py:1-15`](src/utilis.py:1-15), [`.env.example`](.env.example:1)

---

## TD-21: CLI interface with argparse

- **Decision ID:** TD-21
- **Related day:** Day 1
- **Context:** The crawler needs a command-line interface for running crawls with customizable parameters (START_URLS, max_depth, max_concurrent, etc.).
- **Decision:** Use `argparse` to define CLI arguments; map parsed arguments to `AsyncCrawler` constructor parameters; support both interactive and script-based usage.
- **Reason:** `argparse` is included in Python's standard library; provides automatic help generation; supports subcommands for different crawl modes.
- **Alternatives:** `click` library; custom argument parsing; `sys.argv` manual handling.
- **Consequences:** CLI help is available via `--help`; arguments are validated by `argparse`; new subcommands can be added easily; the main entry point is `src/main.py`.
- **Status:** Accepted
- **Evidence:** [`src/main.py:1-45`](src/main.py:1-45), [`src/crawler.bat`](src/crawler.bat:1)

---

## TD-22: Utility functions for common operations

- **Decision ID:** TD-22
- **Related day:** Day 4
- **Context:** The project contains reusable helper functions for URL manipulation, domain extraction, and result formatting that are used across multiple modules.
- **Decision:** Consolidate utility functions in `src/utilis.py`; include functions for normalizing URLs, extracting the domain from a URL, and converting results to CSV format.
- **Reason:** Avoids code duplication; centralizes common logic; makes functions easily testable and maintainable.
- **Alternatives:** Scatter utility functions across modules; use lambda functions inline; external library functions.
- **Consequences:** `src/utilis.py` serves as the single source for URL and result processing; other modules import from `src.utilis`; simplifies testing and future enhancements.
- **Status:** Accepted
- **Evidence:** [`src/utilis.py:1-150`](src/utilis.py:1-150)

---

## TD-23: HttpClient as the async HTTP client wrapper

- **Decision ID:** TD-23
- **Related day:** Day 5
- **Context:** `AsyncCrawler` previously managed `aiohttp.ClientSession` directly. Day 5 requires status-code-aware error classification and automatic retries.
- **Decision:** Create `HttpClient` class wrapping `aiohttp.ClientSession`, classifying HTTP status codes into `TransientError`/`PermanentError`/`HttpError`, and optionally delegating retry logic to `RetryStrategy`.
- **Reason:** Separation of concerns: `AsyncCrawler` focuses on crawl orchestration while `HttpClient` handles HTTP specifics.
- **Alternatives:** Keep direct `aiohttp` usage in `AsyncCrawler`; add error classification inline.
- **Consequences:** `AsyncCrawler` no longer creates `aiohttp.ClientSession` directly; uses `self.http_client.get()` instead.
- **Status:** Accepted
- **Evidence:** [`src/http/http_client.py:29-191`](src/http/http_client.py:29-191), [`src/crawler.py:47-51`](src/crawler.py:47-51)

---

## TD-24: Status-code-aware error classification in HttpClient

- **Decision ID:** TD-24
- **Related day:** Day 5
- **Context:** HTTP responses with different status codes require different handling.
- **Decision:** `HttpClient._classify_response()` maps: 429/500/503 → `TransientError`, 401/403/404 → `PermanentError`, other 4xx/5xx → `HttpError`.
- **Reason:** Enables `RetryStrategy` to retry only transient errors while failing fast on permanent errors.
- **Alternatives:** Treat all 4xx/5xx as `HttpError`; treat all errors as retryable.
- **Consequences:** Callers can distinguish retryable from non-retryable errors by exception type.
- **Status:** Accepted
- **Evidence:** [`src/http/http_client.py:76-82`](src/http/http_client.py:76-82)

---

## TD-25: RetryStrategy with exponential backoff and per-type configuration

- **Decision ID:** TD-25
- **Related day:** Day 5
- **Context:** Day 5 requires retry strategies with configurable error types, limits, and backoff.
- **Decision:** `RetryStrategy` executes an awaitable callable with retries, exponential backoff (`backoff_factor ** attempt`), `retry_on` filter, and per-type `retry_config` overrides. Tracks statistics via `RetryStats`.
- **Reason:** Flexible retry behavior with different limits/backoff per error type. Statistics enable observability.
- **Alternatives:** `aioretry` library; fixed-delay retry; no retry.
- **Consequences:** Retryable errors are retried with increasing delays. Permanent errors are not retried.
- **Status:** Accepted
- **Evidence:** [`src/http/retry_strategy.py:51-224`](src/http/retry_strategy.py:51-224)

---

## TD-26: CrawlerTimeoutError inherits from TransientError

- **Decision ID:** TD-26
- **Related day:** Day 5
- **Context:** Mentor review noted that `CrawlerTimeoutError` did not inherit from `TransientError`, so timeouts were not retryable.
- **Decision:** Changed `CrawlerTimeoutError` to inherit from `TransientError`, making timeouts eligible for retry by default.
- **Reason:** Timeouts are transient network conditions that often succeed on retry.
- **Alternatives:** Keep as direct subclass of `HttpError`; add timeout to `retry_on` explicitly in each `RetryStrategy`.
- **Consequences:** `RetryStrategy` with `retry_on=[TransientError]` or `retry_on=None` will now retry `CrawlerTimeoutError`.
- **Status:** Accepted
- **Evidence:** [`src/exceptions.py:21-23`](src/exceptions.py:21-23)

---

## TD-27: CircuitBreaker with per-domain CLOSED/OPEN/HALF_OPEN states

- **Decision ID:** TD-27
- **Related day:** Day 5
- **Context:** Day 5 requirement 7 asks for a circuit breaker tracking error rates per domain.
- **Decision:** `CircuitBreaker` implements three-state pattern (CLOSED/OPEN/HALF_OPEN) with per-domain state tracking. Failure threshold opens circuit; recovery timeout enables HALF_OPEN probe.
- **Reason:** Prevents cascading failures to already-failing domains. Automatic recovery allows self-healing.
- **Alternatives:** No circuit breaker; simple error-count blocking without state machine.
- **Consequences:** Domains with high error rates are temporarily blocked. `CircuitBreakerOpenError` raised for blocked requests.
- **Status:** Accepted
- **Evidence:** [`src/http/circuit_breaker.py:32-267`](src/http/circuit_breaker.py:32-267)

---

## TD-28: PolitenessManager encapsulating rate limiting, robots.txt, user-agent, delays

- **Decision ID:** TD-28
- **Related day:** Day 4 (refined in Day 5)
- **Context:** Politeness concerns were mixed with crawl logic in `AsyncCrawler`.
- **Decision:** `PolitenessManager` encapsulates `RateLimiter`, `RobotsParser`, user-agent rotation, `min_delay`, `jitter`, crawl-delay, exponential backoff from error count, and monitoring statistics.
- **Reason:** Centralizes politeness logic; `AsyncCrawler` delegates to `self.politeness`. Independently testable.
- **Alternatives:** Keep politeness logic scattered in `AsyncCrawler`.
- **Consequences:** `AsyncCrawler` constructor creates `PolitenessManager` internally; all politeness calls go through `self.politeness.*`.
- **Status:** Accepted
- **Evidence:** [`src/politeness/politeness_manager.py:14-270`](src/politeness/politeness_manager.py:14-270), [`src/crawler.py:58-73`](src/crawler.py:58-73)

---

## TD-29: CrawlEngine with atomic max_pages slot reservation

- **Decision ID:** TD-29
- **Related day:** Day 3 (refined in Day 5)
- **Context:** Mentor review found a race condition where multiple workers could pass the `max_pages` check simultaneously.
- **Decision:** Extract crawl loop into `CrawlEngine` class. Workers atomically reserve a result slot via `asyncio.Condition` before processing. Failed requests release their slot.
- **Reason:** Atomic slot reservation prevents exceeding `max_pages` under concurrent access. Decouples crawl loop from `AsyncCrawler`.
- **Alternatives:** Keep crawl loop in `AsyncCrawler` with simple lock; use `asyncio.Semaphore(max_pages)`.
- **Consequences:** `AsyncCrawler.crawl()` delegates to `CrawlEngine.run()`. `max_pages` limit is strictly enforced.
- **Status:** Accepted
- **Evidence:** [`src/engine/crawl_engine.py:18-235`](src/engine/crawl_engine.py:18-235)

---

## TD-30: Detailed error logging via error_logger in RetryStrategy

- **Decision ID:** TD-30
- **Related day:** Day 5
- **Context:** Day 5 requirement 8 asks for detailed error logging (error type, URL, attempt, delay, final result).
- **Decision:** `RetryStrategy` logs via `error_logger` on every attempt: warning on retry, error on giving up, info on success.
- **Reason:** Observability into retry behavior without caller-side logging. Centralized error log.
- **Alternatives:** No retry logging; logging only in `AsyncCrawler.fetch_url()`.
- **Consequences:** All retry attempts are logged at appropriate levels.
- **Status:** Accepted
- **Evidence:** [`src/logger.py:10`](src/logger.py:10), [`src/http/retry_strategy.py:177-223`](src/http/retry_strategy.py:177-223)

---

## TD-31: Error statistics tracking via RetryStats

- **Decision ID:** TD-31
- **Related day:** Day 5
- **Context:** Day 5 requirement 9 asks for error statistics (errors by type, successful retries, avg retry time, permanent error URLs).
- **Decision:** `RetryStats` dataclass tracks attempt/error counts, per-type errors, successful retries, retry time, and permanent error URLs. `snapshot()` returns plain dict.
- **Reason:** Enables monitoring and alerting on retry effectiveness.
- **Alternatives:** No statistics; external metrics collection; simple counter only.
- **Consequences:** Statistics available via `retry_strategy.stats.snapshot()` and included in `AsyncCrawler.get_monitoring_stats()`.
- **Status:** Accepted
- **Evidence:** [`src/http/retry_strategy.py:17-48`](src/http/retry_strategy.py:17-48), [`src/crawler.py:204-208`](src/crawler.py:204-208)

---

## Notes

- All decisions listed above are verified against the source code in `src/`.
- Where the reason for a decision is not documented in code comments, commit messages, or requirements, it is stated as "Reason not documented".
- This document does not duplicate `docs/SYSTEM_ARCHITECTURE.md`; it focuses on the rationale behind specific implementation choices.
---

## TD-32: Abstract DataStorage base class

- **Decision ID:** TD-32
- **Related day:** Day 6
- **Context:** Day 6 requires asynchronous storage of crawled data in multiple formats (JSON, CSV, database) with a unified interface.
- **Decision:** Create `DataStorage` as an abstract base class with `async save(data: dict)` and `async close()` abstract methods.
- **Reason:** Provides a common interface so `AsyncCrawler` can work with any storage backend without knowing implementation details; enables easy addition of new storage formats.
- **Alternatives:** Concrete storage class with format parameter; protocol/structural typing.
- **Consequences:** All storage backends must inherit from `DataStorage`; `AsyncCrawler` accepts `DataStorage | None` as optional constructor parameter.
- **Status:** Accepted
- **Evidence:** [`src/storage/data_storage.py:1-28`](src/storage/data_storage.py:1-28), [`src/crawler.py:42`](src/crawler.py:42)

---

## TD-33: CrawlResult TypedDict for data structure

- **Decision ID:** TD-33
- **Related day:** Day 6
- **Context:** Day 6 requirement 6 asks for a standardized data structure for stored crawled data.
- **Decision:** Define `CrawlResult` as a `TypedDict` with fields: `url`, `title`, `text`, `links`, `metadata`, `crawled_at`, `status_code`, `content_type`.
- **Reason:** Provides type safety and documentation for the expected shape of crawled page data; matches the structure returned by `fetch_and_parse()`.
- **Alternatives:** Plain `dict` without typing; `dataclass`; Pydantic model.
- **Consequences:** Storage classes accept `dict[str, Any]` but the expected shape is documented via `CrawlResult`; callers can use `CrawlResult` for type hints.
- **Status:** Accepted
- **Evidence:** [`src/storage/models.py:1-13`](src/storage/models.py:1-13)

---

## TD-34: JSONStorage with JSONL format and buffered writes

- **Decision ID:** TD-34
- **Related day:** Day 6
- **Context:** Day 6 requirement 3 asks for JSON storage using `aiofiles` with formatted output and line-by-line writing for large data volumes.
- **Decision:** `JSONStorage` writes each record as a single JSON line (JSONL format) to a file, using `aiofiles` for async I/O; records are buffered in memory and flushed when the buffer reaches `flush_size` (default 100) or on `close()`/`flush()`.
- **Reason:** JSONL format allows appending without rewriting the whole file; buffering reduces disk I/O; `aiofiles` prevents blocking the event loop.
- **Alternatives:** Write a single JSON array (requires rewriting on each append); write synchronously (blocks event loop); no buffering (one write per record).
- **Consequences:** File contains one JSON object per line; partial data may be lost on crash before flush; `flush_size` trades memory for I/O frequency.
- **Status:** Accepted
- **Evidence:** [`src/storage/json_storage.py:11-105`](src/storage/json_storage.py:11-105)

---

## TD-35: CSVStorage with auto-detected headers and buffered writes

- **Decision ID:** TD-35
- **Related day:** Day 6
- **Context:** Day 6 requirement 4 asks for CSV storage with automatic header detection, async row writing, encoding support, and special character handling.
- **Decision:** `CSVStorage` buffers rows in memory, auto-detects fieldnames from the first record (or uses explicit `fieldnames`), writes header on first flush, uses `aiofiles` for async I/O, and relies on `csv.DictWriter` for proper escaping of special characters.
- **Reason:** Auto-detected headers reduce configuration; buffering reduces disk I/O; `csv.DictWriter` handles quoting/escaping correctly; `aiofiles` prevents blocking.
- **Alternatives:** Write each row immediately (more I/O); require explicit fieldnames always; use pandas for CSV writing.
- **Consequences:** Header is written on first flush regardless of whether fieldnames were provided; extra keys in records are ignored (`extrasaction="ignore"`); file is appended to on each flush.
- **Status:** Accepted
- **Evidence:** [`src/storage/csv_storage.py:12-129`](src/storage/csv_storage.py:12-129)

---

## TD-36: PostgreSQLStorage with connection pool and batch inserts

- **Decision ID:** TD-36
- **Related day:** Day 6
- **Context:** Day 6 requirement 5 asks for database storage with `init_db`, `save`, async driver, batch inserts, and indexes.
- **Decision:** `PostgreSQLStorage` uses `asyncpg` with a connection pool; `init_db()` creates the `crawl_results` table matching `CrawlResult` structure plus indexes on `url` and `crawled_at`; records are buffered and inserted in batches via `executemany` when the buffer reaches `batch_size` or on `close()`.
- **Reason:** `asyncpg` is a high-performance async PostgreSQL driver; connection pool enables concurrent access; batch inserts reduce round-trips; indexes support fast lookups.
- **Alternatives:** `aiosqlite` for SQLite; synchronous `psycopg2` (blocks event loop); no batching (one insert per record).
- **Consequences:** Requires a running PostgreSQL server; `asyncpg` is an additional dependency; failed batches are re-queued for retry on next save; `init_db()` must be called before `save()`.
- **Status:** Accepted
- **Evidence:** [`src/storage/postgresql_storage.py:10-182`](src/storage/postgresql_storage.py:10-182), [`requirements.txt`](requirements.txt:7)

---

## TD-37: Storage integration in AsyncCrawler and CrawlEngine

- **Decision ID:** TD-37
- **Related day:** Day 6
- **Context:** Day 6 requirement 7 asks to integrate storage with `AsyncCrawler` with automatic saving after each page is processed.
- **Decision:** `AsyncCrawler` accepts an optional `storage: DataStorage | None` parameter; `CrawlEngine._process_url()` calls `self._crawler.storage.save(parsed)` after successfully storing a result in memory; `AsyncCrawler.close()` calls `storage.close()` to flush remaining buffered records.
- **Reason:** Automatic saving ensures data is persisted as pages are crawled; errors in storage are caught and logged without breaking the crawl; `close()` ensures buffers are flushed on shutdown.
- **Alternatives:** Save only at end of crawl; save in `AsyncCrawler.fetch_and_parse()` instead of `CrawlEngine`; no storage integration (manual saving by caller).
- **Consequences:** Storage errors are logged via `error_logger` and do not interrupt crawling; `storage.close()` is called from `AsyncCrawler.close()`; `CrawlEngine` depends on `AsyncCrawler.storage` attribute.
- **Status:** Accepted
- **Evidence:** [`src/crawler.py:42, 80`](src/crawler.py:42, 80), [`src/crawler.py:154-158`](src/crawler.py:154-158), [`src/engine/crawl_engine.py:148-155`](src/engine/crawl_engine.py:148-155)

---

## TD-38: Storage error handling — fail-open with logging

- **Decision ID:** TD-38
- **Related day:** Day 6
- **Context:** Day 6 requirement 8 asks to handle storage errors without crashing the crawler.
- **Decision:** All storage `save()` methods catch exceptions internally, log via `error_logger`, and continue execution; `CrawlEngine._process_url()` wraps `storage.save()` in a try/except that logs errors but does not re-raise; `AsyncCrawler.close()` calls `storage.close()` which also catches and logs errors.
- **Reason:** Storage failures (disk full, DB unreachable, permission errors) must not prevent crawling; errors are logged for observability; crawler continues operating even if storage is temporarily unavailable.
- **Alternatives:** Propagate storage errors to stop the crawl; retry storage writes with backoff; silent failure without logging.
- **Consequences:** Crawler is resilient to storage failures; some data may be lost if storage is down; errors are visible in logs for debugging.
- **Status:** Accepted
- **Evidence:** [`src/storage/json_storage.py:71-76`](src/storage/json_storage.py:71-76), [`src/storage/csv_storage.py:69-74`](src/storage/csv_storage.py:69-74), [`src/storage/postgresql_storage.py:118-123, 159-167`](src/storage/postgresql_storage.py:118-123, 159-167), [`src/engine/crawl_engine.py:149-155`](src/engine/crawl_engine.py:149-155)