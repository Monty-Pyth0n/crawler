"""JSON Lines (JSONL) storage backend using :mod:`aiofiles`.

Writes one JSON object per line to a file, appending asynchronously. Records
are buffered and flushed in batches to reduce the number of file open/write
cycles, improving write throughput under high concurrency.
"""

import asyncio
import json
from typing import Any

import aiofiles

from ..logger import error_logger
from .data_storage import DataStorage


class JSONStorage(DataStorage):
    """Asynchronous JSON Lines (JSONL) storage.

    Appends each crawled page as a single JSON object per line. Uses
    :mod:`aiofiles` for non-blocking file I/O. Records are buffered in memory
    and flushed to disk when the buffer reaches :attr:`flush_size` records or
    when :meth:`close` / :meth:`flush` is called.

    Args:
        filepath: Path to the JSONL file to write to.
        indent: Indentation for ``json.dumps`` formatted output. Use ``None``
            for compact single-line output.
        ensure_ascii: Passed to ``json.dumps``; when ``False``, non-ASCII
            characters are written as-is.
        flush_size: Number of records to buffer before flushing to disk
            (default 100).
    """

    def __init__(
        self,
        filepath: str,
        indent: int | None = 2,
        ensure_ascii: bool = False,
        flush_size: int = 100,
    ) -> None:
        self.filepath = filepath
        self.indent = indent
        self.ensure_ascii = ensure_ascii
        self.flush_size = max(1, flush_size)

        self._buffer: list[str] = []
        self._lock = asyncio.Lock()

    async def save(self, data: dict[str, Any]) -> None:
        """Append a single data record as a JSON line to the buffer.

        When the buffer reaches :attr:`flush_size`, all buffered lines are
        written to disk in a single append operation. If writing fails, the
        error is logged and execution continues — the crawler is not
        interrupted by storage failures.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:
            line = json.dumps(
                data,
                indent=self.indent,
                ensure_ascii=self.ensure_ascii,
            )

            async with self._lock:
                self._buffer.append(line + "\n")
                should_flush = len(self._buffer) >= self.flush_size
                buffer_to_flush = self._buffer if should_flush else None
                if should_flush:
                    self._buffer = []

            if buffer_to_flush is not None:
                await self._flush_locked(buffer_to_flush)
        except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
            error_logger.error(
                "JSONStorage: failed to save data for %s: %s",
                data.get("url", "<unknown>"),
                exc,
            )

    async def _flush_locked(self, lines: list[str]) -> None:
        """Write a list of JSON lines to disk (called with _lock held)."""
        if not lines:
            return
        content = "".join(lines)
        async with aiofiles.open(self.filepath, mode="a", encoding="utf-8") as f:
            await f.write(content)

    async def flush(self) -> None:
        """Flush any buffered records to disk immediately."""
        async with self._lock:
            buffer_to_flush = self._buffer
            self._buffer = []
        if buffer_to_flush:
            try:
                await self._flush_locked(buffer_to_flush)
            except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
                error_logger.error(
                    "JSONStorage: failed to flush buffer: %s", exc
                )

    async def close(self) -> None:
        """Flush any remaining buffered records to disk.

        After close, no further writes should be performed on this storage
        instance.
        """
        await self.flush()
