import json
from pathlib import Path

from src.crawler import AsyncCrawler
from src.exceptions import NetworkError, TransientError
from src.http.circuit_breaker import CircuitBreaker
from src.http.retry_strategy import RetryStrategy
from src.logger import crawler_logger


async def demo_day5() -> None:
    """Day 5: Error Handling and Automatic Retries Demo"""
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
