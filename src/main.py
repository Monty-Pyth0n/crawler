import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "d:\\Git\\crawler")

from src.logger import crawler_logger
from src.models import AsyncCrawler

# ======================================
# Day 1: Basic Asynchronous HTTP Client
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
        results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=10,
            max_depth=2,
            same_domain_only=True,
            exclude_patterns=None,
            include_patterns=None,
        )

        print("=" * 60)
        print("\nFinal Results:")
        print(f"  Processed pages: {len(results)}")
        print(f"  Visited URLs: {len(crawler.visited_urls)}")
        print(f"  Errors: {len(crawler.failed_urls)}")

        # Save all discovered data to file (parsed by HTMLParser)
        output_path = Path("crawl_results.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

        print(f"  Data saved to: {output_path.resolve()}")

        # Print summary of first result if available
        if results:
            first = results[0]
            print("\nSample page data (extracted by HTMLParser):")
            print(f"  URL:         {first.get('url')}")
            print(f"  Title:       {first.get('title', 'N/A')}")
            print(f"  Text length: {len(first.get('text', ''))} chars")
            print(f"  Links found: {len(first.get('links', []))}")
            print(f"  Metadata:    {first.get('metadata')}")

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

    print("\n--- Crawler Configuration ---")
    print(f"  max_concurrent   : {crawler.max_concurrent}")
    print("  requests_per_sec : 2.0")
    print("  respect_robots   : True")
    print("  min_delay        : 0.5 sec")
    print("  user_agent       : MyBot/1.0")

    # URLs to crawl. Includes example.com pages (typically allowed) and
    # paths that are commonly disallowed via robots.txt to demonstrate
    # the blocking behaviour.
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
        results = await crawler.crawl(
            start_urls=urls,
            max_pages=len(urls),
            max_depth=1,
            same_domain_only=True,
            respect_robots=True,
        )
        elapsed = time.perf_counter() - start_time

        # --- Crawl results ---
        print("\n--- Crawl Results ---")
        print(f"  Pages processed : {len(results)}")
        print(f"  URLs visited    : {len(crawler.visited_urls)}")
        print(f"  Errors / blocked: {len(crawler.failed_urls)}")
        print(f"  Elapsed time    : {elapsed:.2f} sec")

        # --- Robots.txt blocked URLs (Task 4 & 8) ---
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

        # --- Rate monitoring statistics (Task 7) ---
        print("\n--- Rate Monitoring Statistics (Task 7) ---")
        stats = crawler.get_monitoring_stats()
        print(f"  Request count        : {stats['request_count']}")
        print(f"  Request rate         : {stats['request_rate_per_second']} req/sec")
        print(f"  Average delay        : {stats['average_delay_seconds']} sec")
        print(f"  Robots.txt blocked   : {stats['robots_blocked_count']}")

        # --- Sample crawled results ---
        if results:
            print("\n--- Sample Crawled Pages ---")
            for i, result in enumerate(results[:4], 1):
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
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n  Full results saved to: {output_path.resolve()}")

    finally:
        await crawler.close()


if __name__ == "__main__":
    asyncio.run(main())
