import json
import time
from pathlib import Path

from src.crawler import AsyncCrawler


async def demo_day4() -> None:
    """Day 4: Rate Limiting and Politeness Rules Demo"""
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
