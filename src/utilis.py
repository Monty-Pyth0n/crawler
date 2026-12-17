import time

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
