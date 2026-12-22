import json
from pathlib import Path

from src.crawler import AsyncCrawler


async def demo_day3() -> None:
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
