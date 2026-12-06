import asyncio
import time

from src.logger import logger
from src.models import AsyncCrawler


async def download_sequential(crawler: AsyncCrawler, urls: list[str]) -> dict[str, str]:
    """Скачивание URL последовательно."""
    results = {}
    for url in urls:
        try:
            text = await crawler.fetch_url(url)
            results[url] = text
            logger.info(f"[OK] {url} — {len(text)} символов")
        except Exception as exc:
            logger.error(f"[FAIL] {url} — {type(exc).__name__}: {exc}")
    return results


async def download_parallel(crawler: AsyncCrawler, urls: list[str]) -> dict[str, str]:
    """Скачивание URL параллельно."""
    results = await crawler.fetch_urls(urls)
    for url, text in results.items():
        logger.info(f"[OK] {url} — {len(text)} символов")
    return results


async def main():
    urls = [
        "https://example.com",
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
        # Последовательное скачивание
        print("\n" + "=" * 60)
        print("ПОСЛЕДОВАТЕЛЬНОЕ СКАЧИВАНИЕ")
        print("=" * 60)
        start_seq = time.perf_counter()
        seq_results = await download_sequential(crawler, urls)
        seq_time = time.perf_counter() - start_seq
        print(f"\nВремя последовательного скачивания: {seq_time:.2f} сек")
        print(f"Успешно скачано: {len(seq_results)} из {len(urls)}")

        # Закрываем и создаём новую сессию для параллельного скачивания
        await crawler.close()
        crawler = AsyncCrawler(max_concurrent=5)

        # Параллельное скачивание
        print("\n" + "=" * 60)
        print("ПАРАЛЛЕЛЬНОЕ СКАЧИВАНИЕ")
        print("=" * 60)
        start_par = time.perf_counter()
        par_results = await download_parallel(crawler, urls)
        par_time = time.perf_counter() - start_par
        print(f"\nВремя параллельного скачивания: {par_time:.2f} сек")
        print(f"Успешно скачано: {len(par_results)} из {len(urls)}")

        # Сравнение
        print("\n" + "=" * 60)
        print("СРАВНЕНИЕ")
        print("=" * 60)
        speedup = seq_time / par_time if par_time > 0 else 0
        print(f"Последовательно: {seq_time:.2f} сек")
        print(f"Параллельно:     {par_time:.2f} сек")
        print(f"Ускорение:       {speedup:.2f}x")
        print(f"Экономия времени: "
              f"{seq_time - par_time:.2f} сек ({(1 - par_time / seq_time) * 100:.1f}%)"
              )

    finally:
        await crawler.close()


if __name__ == "__main__":
    asyncio.run(main())
