"""CSV storage backend using :mod:`aiofiles` and :mod:`csv`.

Writes crawled page data as CSV rows. Headers are auto-detected from the
first record written and subsequent rows use the same column order. Records
are buffered and flushed in batches to reduce file open/write cycles.
Uses :mod:`csv.writer` for proper handling of special characters (quotes,
commas, newlines) and :mod:`aiofiles` for non-blocking file I/O.
"""

import asyncio
import csv
import io
from typing import Any

import aiofiles

from ..logger import error_logger
from .data_storage import DataStorage


class CSVStorage(DataStorage):
    """Asynchronous CSV storage.

    Appends each crawled page as a CSV row. The header row is written
    automatically on the first flush based on the keys of the first data
    record (or from ``fieldnames`` if provided). Records are buffered in
    memory and flushed to disk when the buffer reaches :attr:`flush_size`
    records or when :meth:`close` / :meth:`flush` is called.

    Args:
        filepath: Path to the CSV file to write to.
        encoding: Text encoding for the file (default ``"utf-8"``).
        fieldnames: Optional explicit list of column names. If not provided,
            headers are inferred from the first saved record.
        flush_size: Number of records to buffer before flushing to disk
            (default 100).
    """

    def __init__(
        self,
        filepath: str,
        encoding: str = "utf-8",
        fieldnames: list[str] | None = None,
        flush_size: int = 100,
    ) -> None:
        self.filepath = filepath
        self.encoding = encoding
        self._fieldnames = list(fieldnames) if fieldnames is not None else None
        self.flush_size = max(1, flush_size)

        # Header is written on first flush, regardless of whether fieldnames
        # were provided in the constructor.
        self._header_written = False
        self._buffer: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()

    async def save(self, data: dict[str, Any]) -> None:
        """Append a single data record to the buffer.

        When the buffer reaches :attr:`flush_size`, all buffered rows (plus
        the header if not yet written) are written to disk in a single append
        operation. If writing fails, the error is logged and execution
        continues — the crawler is not interrupted by storage failures.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:
            async with self._lock:
                self._buffer.append(data)
                should_flush = len(self._buffer) >= self.flush_size
                buffer_to_flush = self._buffer if should_flush else None
                if should_flush:
                    self._buffer = []

            if buffer_to_flush is not None:
                await self._flush_locked(buffer_to_flush)
        except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
            error_logger.error(
                "CSVStorage: failed to save data for %s: %s",
                data.get("url", "<unknown>"),
                exc,
            )

    def _serialize_buffer(self, rows: list[dict[str, Any]]) -> str:
        """Serialize a list of row dicts to a CSV string (header + rows)."""
        buffer = io.StringIO()
        # Determine fieldnames: use constructor-provided or infer from rows.
        fieldnames = self._fieldnames
        if fieldnames is None and rows:
            fieldnames = list(rows[0].keys())
            self._fieldnames = fieldnames

        writer = csv.DictWriter(
            buffer,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )

        if not self._header_written:
            writer.writeheader()
            self._header_written = True

        for row in rows:
            writer.writerow(row)

        return buffer.getvalue()

    async def _flush_locked(self, rows: list[dict[str, Any]]) -> None:
        """Write buffered rows to disk (called with _lock held)."""
        if not rows:
            return
        csv_content = self._serialize_buffer(rows)
        async with aiofiles.open(
            self.filepath, mode="a", encoding=self.encoding, newline=""
        ) as f:
            await f.write(csv_content)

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
                    "CSVStorage: failed to flush buffer: %s", exc
                )

    async def close(self) -> None:
        """Flush any remaining buffered records to disk.

        After close, no further writes should be performed on this storage
        instance.
        """
        await self.flush()
