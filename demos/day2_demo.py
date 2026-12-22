import json

from src.crawler import AsyncCrawler


async def demo_day2() -> None:
    """Day 2: HTML Parsing and Data Extraction Demo"""
    urls = [
        "https://example.com",
        "https://example.org",
    ]
    crawler = AsyncCrawler(max_concurrent=5)

    try:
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
