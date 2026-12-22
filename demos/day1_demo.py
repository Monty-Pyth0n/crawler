import time
from functools import wraps
from typing import Any

from src.crawler import AsyncCrawler
from src.logger import crawler_logger


def measure_download(func: Any) -> Any:
    """Decorator to measure execution time and counts successful downloads."""
    @wraps(func)
    async def wrapper(crawler: AsyncCrawler, urls: list[str],
                      *args: Any, **kwargs: Any
    ) -> float:
        start = time.perf_counter()
        results = await func(crawler, urls, *args, **kwargs)
        elapsed = time.perf_counter() - start
        success = sum(1 for _, text in results if text is not None)
        print(f"\nDownload time: {elapsed:.2f} sec")
        print(f"Downloaded successfully: {success} out of {len(urls)}")
        return elapsed
    return wrapper


@measure_download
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


@measure_download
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


async def demo_day1() -> None:
    """Day 1: Basic Asynchronous HTTP Client Demo"""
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
        seq_time = await download_sequential(crawler, urls)

        # Close the current session and create a new one for parallel downloads
        await crawler.close()
        crawler = AsyncCrawler(max_concurrent=3)

        # Parallel URL downloads
        print("\n--- Parallel URL downloads ---\n")
        par_time = await download_parallel(crawler, urls)

        # Comparison
        print("\n--- COMPARISON ---\n")
        speedup = seq_time / par_time if par_time > 0 else 0
        print(f"Sequentially: {seq_time:.2f} sec")
        print(f"Parallel:     {par_time:.2f} sec")
        print(f"Acceleration:       {speedup:.2f}x")
        print(f"Time Savings: "
              f"{seq_time - par_time:.2f} sec ({(1 - par_time / seq_time) * 100:.1f}%)"
              )

    finally:
        await crawler.close()
