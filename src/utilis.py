import json
import time
from datetime import datetime
from typing import Any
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

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

def json_default(obj: Any) -> str:
    """JSON serializer for objects not serializable by default json code."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def format_json_line(
    data: dict[str, Any],
    *,
    ensure_ascii: bool = False,
    indent: int | None = None,
) -> str:
    """Serialize one record as a single JSON Lines entry (with trailing newline)."""
    return json.dumps(
        data,
        default=json_default,
        ensure_ascii=ensure_ascii,
        indent=indent,
    ) + "\n"


def format_csv_row(data: dict[str, Any]) -> dict[str, Any]:
    """Identity — CSVStorage serializes rows in its own _write_batch."""
    return data
