import time
from urllib.parse import urlparse

# ======================================
# Day 3: Managing Concurrency and Queues
# ======================================

def display_progress(
    processed: int,
    queue_size: int,
    error_count: int,
    start_time: float,
) -> None:
    elapsed = time.time() - start_time

    speed = processed / elapsed if elapsed > 0 else 0

    print(
        f"\rProcessed: {processed} | "
        f"Queue: {queue_size} | "
        f"Errors: {error_count} | "
        f"Speed: {speed:.2f} pages/s",
        end="",
        flush=True,
    )


def display_summary(
    processed: int,
    start_time: float,
) -> None:
    elapsed = time.time() - start_time

    speed = processed / elapsed if elapsed > 0 else 0

    print(
        f"\nFinished: {processed} pages processed in "
        f"{elapsed:.1f}s (@ {speed:.2f} pages/s)"
    )


def url_allowed(
    url: str,
    start_domain: str,
    same_domain_only: bool,
    exclude_patterns: list[str] | None,
    include_patterns: list[str] | None,
) -> bool:
    if same_domain_only:
        domain = urlparse(url).netloc
        if domain != start_domain:
            return False
    if exclude_patterns:
        for pattern in exclude_patterns:
            if pattern in url:
                return False
    if include_patterns:
        matched = any(pattern in url for pattern in include_patterns)
        if not matched:
            return False
    return True
