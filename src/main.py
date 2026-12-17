import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "d:\\Git\\crawler")

from src.logger import crawler_logger
from src.models import AsyncCrawler
from src.models.circuit_breaker import CircuitBreaker
from src.models.retry_strategy import RetryStrategy, RetryStats
from src.exceptions import TransientError, NetworkError, PermanentError

# ======================================
# ------ Asynchronous Web Crawler ------
# ======================================

async def download_sequential(crawler: AsyncCrawler, urls: list[str]
    ) -> list[tuple[str, str | None]]:
    """Downloading URLs sequentially."""
    results: list[tuple[str, str | None]] = []
    for url in urls:
        try:
            text = await crawler.fetch_url(url)
            results.append((url, text))
            crawler_logger.info(f"[OK] {url} — {len(text)} characters")
        except Exception as exc:
            results.append((url, None))
            crawler_logger.error(f"[FAIL] {url} — {type(exc).__name__}: {exc}")
    return results


async def download_parallel(crawler: AsyncCrawler, urls: list[str]
    ) -> list[tuple[str, str | None]]:
    """Parallel URL downloads."""
    results_dict = await crawler.fetch_urls(urls)
    results: list[tuple[str, str | None]] = []
    for url in urls:
        text = results_dict.get(url)
        if text is not None:
            results.append((url, text))
            crawler_logger.info(f"[OK] {url} — {len(text)} characters")
        else:
            results.append((url, None))
            crawler_logger.error(f"[FAIL] {url} — download error")
    return results


async def main() -> None:

    # day1
    print("===============================")
    print("Basic Asynchronous HTTP Client")
    print("===============================")

    urls = [
        "https://example.com",
        "https://example.org",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/status/404",
        "https://httpbin.org/status/500",
        "https://nonexistent.invalid.domain",
        "https://example.com",
    ]

    crawler = AsyncCrawler(max_concurrent=5)

    try:
        # Downloading URLs sequentially
        print("\n--- Downloading URLs sequentially ---\n")
        start_seq = time.perf_counter()
        seq_results = await download_sequential(crawler, urls)
        seq_time = time.perf_counter() - start_seq
        seq_success = sum(1 for _, text in seq_results if text is not None)
        print(f"\nSequential download time: {seq_time:.2f} sec")
        print(f"Downloaded successfully: {seq_success} out of {len(urls)}")

        # Close the current session and create a new one for parallel downloads
        await crawler.close()
        crawler = AsyncCrawler(max_concurrent=3)

        # Parallel URL downloads
        print("\n--- Parallel URL downloads ---\n")
        start_par = time.perf_counter()
        par_results = await download_parallel(crawler, urls)
        par_time = time.perf_counter() - start_par
        par_success = sum(1 for _, text in par_results if text is not None)
        print(f"\nParallel download time: {par_time:.2f} sec")
        print(f"Downloaded successfully: {par_success} out of {len(urls)}")

        # Comparison
        print("\n--- COMPARISON ---\n")
        speedup = seq_time / par_time if par_time > 0 else 0
        print(f"Sequentially: {seq_time:.2f} sec")
        print(f"Parallel:     {par_time:.2f} sec")
        print(f"Acceleration:       {speedup:.2f}x")
        print(f"Time Savings: "
              f"{seq_time - par_time:.2f} sec ({(1 - par_time / seq_time) * 100:.1f}%)"
              )

        # day2
        print("===============================")
        print("HTML Parsing and Data Extraction")
        print("===============================\n")

        print(f"--- Parsing of '{urls[0]}' and '{urls[1]}' websites ---\n")
        for url in urls[:2]:
            result = await crawler.fetch_and_parse(url)
            print(f"Website: '{url}'")
            output = {
                "url": result["url"],
                "title": result["metadata"]["title"],
                "text_length": len(result["text"]),
                "links_count": len(result["links"]),
                "links": result["links"],
                "images_count": len(result.get("images", [])),
            }
            print(json.dumps(output, ensure_ascii=False, indent=2),"\n")

    finally:
        await crawler.close()

    # day3
    print("===============================")
    print("Managing Concurrency and Queues")
    print("===============================\n")

    # Create crawler with concurrency limit only
    # max_depth is set per-crawl call
    crawler = AsyncCrawler(max_concurrent=5)

    try:
        # Crawl example.com with limits
        # same_domain_only=True ensures we only stay on example.com
        # max_depth=2 limits crawling to 2 levels deep
        print("--- Starting crawl of example.com with max_depth=2, max_pages=10...---")
        print("=" * 60)
        crawl_results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=10,
            max_depth=2,
            same_domain_only=True,
            exclude_patterns=None,
            include_patterns=None,
        )

        print("=" * 60)
        print("\nFinal Results:")
        print(f"  Processed pages: {len(crawl_results)}")
        print(f"  Visited URLs: {len(crawler.visited_urls)}")
        print(f"  Errors: {len(crawler.failed_urls)}")

        # Save all discovered data to file (parsed by HTMLParser)
        output_path = Path("crawl_results.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(crawl_results, f, ensure_ascii=False, indent=2)

        print(f"  Data saved to: {output_path.resolve()}")

        # Print summary of first result if available
        if crawl_results:
            first = crawl_results[0]
            print("\nSample page data (extracted by HTMLParser):")
            print(f"  URL:         {first.get('url')}")
            print(f"  Title:       {first.get('title', 'N/A')}")
            print(f"  Text length: {len(first.get('text', ''))} chars")
            print(f"  Links found: {len(first.get('links', []))}")
            print(f"  Metadata:    {first.get('metadata')}\n")

    finally:
        await crawler.close()

    # day4
    print("===============================")
    print("Rate Limiting and Politeness Rules")
    print("===============================\n")

    # Example configuration from DAY_04.md requirements
    crawler = AsyncCrawler(
        max_concurrent=5,
        requests_per_second=2.0,  # 2 requests per second
        respect_robots=True,
        min_delay=0.5,  # at least 0.5 seconds between requests
        user_agent="MyBot/1.0",
    )

    print("--- Crawler Configuration ---")
    print(f"  max_concurrent   : {crawler.max_concurrent}")
    print("  requests_per_sec : 2.0")
    print("  respect_robots   : True")
    print("  min_delay        : 0.5 sec")
    print("  user_agent       : MyBot/1.0")

    # URLs to crawl. Includes example.com pages (typically allowed) and
    # paths that are commonly disallowed via robots.txt to demonstrate
    # the blocking behavior.
    urls = [
        "https://example.com",
        "https://example.com/about",
        "https://example.com/faq",
        "https://example.com/contact",
        "https://example.com/privacy",
        "https://example.com/admin",        # often disallowed by robots.txt
        "https://example.com/private",      # often disallowed by robots.txt
    ]

    print(f"\n--- Starting crawl of {len(urls)} URLs ---")
    print("  Target domain   : example.com")
    print("  User-Agent      : MyBot/1.0")
    print("  Rate limit      : 2 requests/sec")
    print("  Min delay       : 0.5 sec")
    print("  Robots.txt check: Enabled")
    print()

    start_time = time.perf_counter()

    try:
        crawl_results = await crawler.crawl(
            start_urls=urls,
            max_pages=len(urls),
            max_depth=1,
            same_domain_only=True,
            respect_robots=True,
        )
        elapsed = time.perf_counter() - start_time

        # --- Crawl results ---
        print("\n--- Crawl Results ---")
        print(f"  Pages processed : {len(crawl_results)}")
        print(f"  URLs visited    : {len(crawler.visited_urls)}")
        print(f"  Errors / blocked: {len(crawler.failed_urls)}")
        print(f"  Elapsed time    : {elapsed:.2f} sec")

        # --- Robots.txt blocked URLs ---
        blocked = [
            (url, reason)
            for url, reason in crawler.failed_urls.items()
            if "Blocked by robots.txt" in reason
        ]
        print("\n--- Robots.txt Blocked URLs ---")
        if blocked:
            for url, reason in blocked:
                print(f"  BLOCKED : {url} — {reason}")
        else:
            print(
                "  No URLs were blocked by robots.txt (all crawled URLs were allowed)."
                )

        # --- Rate monitoring statistics ---
        print("\n--- Rate Monitoring Statistics ---")
        stats = crawler.get_monitoring_stats()
        print(f"  Request count        : {stats['request_count']}")
        print(f"  Request rate         : {stats['request_rate_per_second']} req/sec")
        print(f"  Average delay        : {stats['average_delay_seconds']} sec")
        print(f"  Robots.txt blocked   : {stats['robots_blocked_count']}")

        # --- Sample crawled results ---
        if crawl_results:
            print("\n--- Sample Crawled Pages ---")
            for i, result in enumerate(crawl_results[:4], 1):
                title = result.get("metadata", {}).get("title", "N/A")
                text_len = len(result.get("text", ""))
                links_cnt = len(result.get("links", []))
                print(f"  {i}. {result['url']}")
                print(f"     Title      : {title}")
                print(f"     Text length: {text_len} chars")
                print(f"     Links found: {links_cnt}")

        # --- Save results to file ---
        output_path = Path("day4_demo_results.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(crawl_results, f, ensure_ascii=False, indent=2)
        print(f"\n  Full results saved to: {output_path.resolve()}")

    finally:
        await crawler.close()

    # day5
    print("\n===============================")
    print("Error Handling and Automatic Retries")
    print("===============================\n")

    print("--- Error Handling Setup ---\n")

    retry_strategy = RetryStrategy(
        max_retries=3,
        backoff_factor=2.0,
        retry_on=[TransientError, NetworkError],
    )

    circuit_breaker = CircuitBreaker(
        failure_threshold=0.5,
        recovery_timeout=5.0,
    )

    crawler = AsyncCrawler(
        max_concurrent=5,
        retry_strategy=retry_strategy,
        circuit_breaker=circuit_breaker,
    )

    # URLs exercising different error types:
    # - 503 (transient, retryable)
    # - 404 (permanent, not retryable)
    # - nonexistent domain (network error, retryable)
    demo_urls = [
        "https://httpbin.org/status/503",
        "https://httpbin.org/status/404",
        "https://nonexistent.invalid.domain",
        "https://example.com",
    ]

    print("  Retry strategy : max_retries=3, backoff_factor=2.0")
    print(f"  Retry on       : {[e.__name__ for e in (retry_strategy.retry_on or [])]}")
    print("  Circuit breaker: failure_threshold=0.5, recovery_timeout=5.0s")
    print(f"  Target URLs    : {demo_urls}\n")

    try:
        results: list[tuple[str, str | None]] = []
        for url in demo_urls:
            try:
                text = await crawler.fetch_url(url)
                results.append((url, text))
                crawler_logger.info(f"[OK] {url} — {len(text)} characters")
            except Exception as exc:
                results.append((url, None))
                crawler_logger.error(
                    f"[FAIL] {url} — {type(exc).__name__}: {exc}"
                )

        # --- Display error statistics ---
        print("\n--- Error Statistics ---")
        stats = crawler.get_monitoring_stats()
        retry_stats = retry_strategy.stats.snapshot()
        print(f"  Total attempts    : {retry_stats['total_attempts']}")
        print(f"  Total errors      : {retry_stats['total_errors']}")
        print(f"  Errors by type    : {retry_stats['errors_by_type']}")
        print(f"  Successful retries: {retry_stats['successful_retries']}")
        print(f"  Avg retry time    : {retry_stats['average_retry_time_seconds']} sec")
        print(f"  Permanent URLs    : {retry_stats['permanent_error_urls']}")

        # --- Save error report ---
        report_path = Path("day5_error_report.json")
        report = {
            "retry_strategy": retry_stats,
            "results": [
                {"url": url, "success": text is not None}
                for url, text in results
            ],
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\n  Error report saved to: {report_path.resolve()}")
    finally:
        await crawler.close()

if __name__ == "__main__":
    asyncio.run(main())
