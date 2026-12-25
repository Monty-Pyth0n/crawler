import csv
import json
from pathlib import Path

from src.crawler import AsyncCrawler
from src.storage.csv_storage import CSVStorage
from src.storage.json_storage import JSONStorage
from src.storage.postgresql_storage import PostgreSQLStorage


async def demo_day6() -> None:
    """Day 6: Data Storage and File Operations Demo"""
    print("\n===============================")
    print("Data Storage and File Operations")
    print("===============================\n")

    # --- Setup storage backends ---
    json_path = Path("day6_json.jsonl")
    csv_path = Path("day6_csv.csv")

    json_storage = JSONStorage(
        filepath=str(json_path),
        indent=None,
        ensure_ascii=False,
        flush_size=10,
    )
    csv_storage = CSVStorage(
        filepath=str(csv_path),
        encoding="utf-8",
        flush_size=10,
    )

    # PostgreSQL storage (optional, requires running PostgreSQL instance)
    pg_storage = None
    try:
        pg_storage = PostgreSQLStorage(
            host="localhost",
            port=5432,
            database="crawler",
            user="postgres",
            password="postgres",
            table_name="crawl_results",
            batch_size=10,
        )
        await pg_storage.init_db()
        print("  PostgreSQL storage initialized\n")
    except Exception as exc:
        print(f"  PostgreSQL unavailable (skipped): {exc}\n")
        pg_storage = None

    # Create crawler with JSON storage
    crawler = AsyncCrawler(
        max_concurrent=3,
        storage=json_storage,
    )

    demo_urls = [
        "https://example.com",
        "https://example.org",
    ]

    print("--- Crawler Configuration ---")
    print(f"  max_concurrent : {crawler.max_concurrent}")
    print(f"  JSON storage   : {json_path}")
    print(f"  CSV storage    : {csv_path}")
    print(f"  Target URLs    : {demo_urls}\n")

    try:
        # --- Crawl ---
        print("--- Starting crawl ---")
        crawl_results = await crawler.crawl(
            start_urls=demo_urls,
            max_pages=len(demo_urls),
            max_depth=1,
            same_domain_only=False,
        )
        print(f"  Pages processed : {len(crawl_results)}\n")

        # --- Flush JSON storage before reading ---
        await json_storage.close()
        print("  JSON storage flushed to disk\n")

        # --- Save crawl results also to CSV storage ---
        print("--- Saving results to CSV ---")
        for result in crawl_results:
            await csv_storage.save(result)
        await csv_storage.close()
        print(f"  Records saved   : {len(crawl_results)}\n")

        # --- Save crawl results to PostgreSQL (if available) ---
        if pg_storage is not None:
            print("--- Saving results to PostgreSQL ---")
            for result in crawl_results:
                await pg_storage.save(result)
            await pg_storage.close()
            print(f"  Records saved   : {len(crawl_results)}\n")

        # --- Display crawl statistics ---
        print("--- Crawl Statistics ---")
        for i, result in enumerate(crawl_results, 1):
            title = result.get("metadata", {}).get("title", "N/A")
            text_len = len(result.get("text", ""))
            links_cnt = len(result.get("links", []))
            print(f"  {i}. {result['url']}")
            print(f"     Title      : {title}")
            print(f"     Text length: {text_len} chars")
            print(f"     Links found: {links_cnt}")
        print()

        # --- Read back and display saved JSON data ---
        print("--- Reading back saved JSON data ---")
        if json_path.exists():
            with open(json_path, encoding="utf-8") as f:
                lines = f.readlines()
            print(f"  Records in JSON file: {len(lines)}")
            for i, line in enumerate(lines, 1):
                record = json.loads(line)
                print(
                    f"  {i}. {record.get('url', 'N/A')} "
                    f"| status={record.get('status_code', 'N/A')} "
                    f"| title={record.get('metadata', {}).get('title', 'N/A')}"
                )
        else:
            print("  No JSON data found.")
        print()

        # --- Read back and display saved CSV data ---
        print("--- Reading back saved CSV data ---")
        if csv_path.exists():
            with open(csv_path, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                records = list(reader)
            print(f"  Records in CSV file: {len(records)}")
            if records:
                print(f"  Header             : {', '.join(records[0].keys())}")
                for i, record in enumerate(records, 1):
                    url = record.get("url", "N/A")
                    print(f"  {i}. {url[:120]}")
        else:
            print("  No CSV data found.")
        print()

        # --- Read back and display saved PostgreSQL data ---
        if pg_storage is not None:
            print("--- Reading back saved PostgreSQL data ---")
            try:
                await pg_storage._ensure_pool()
                assert pg_storage._pool is not None
                async with pg_storage._pool.acquire() as conn:
                    rows = await conn.fetch(
                        f"SELECT url, status_code, title"
                        f"FROM {pg_storage.table_name} ORDER BY id"
                    )
                print(f"  Records in PostgreSQL: {len(rows)}")
                for i, row in enumerate(rows, 1):
                    print(
                        f"  {i}. {row['url']} |"
                        f"  status={row['status_code']} |"
                        f"  title={row['title']}"
                    )
                await pg_storage.close()
            except Exception as exc:
                print(f"  Failed to read from PostgreSQL: {exc}")
            print()

    finally:
        await crawler.close()
