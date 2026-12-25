import csv
import io
import os
from typing import Any

import aiofiles

from ..utilis import format_csv_row
from .data_storage import BufferedDataStorage

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

class CSVStorage(BufferedDataStorage):
    """Asynchronous CSV storage that appends crawled pages as rows.

    Records are buffered in memory and written to disk in batches when the
    buffer reaches :attr:`flush_size`. The header row is written automatically
    on the first flush: from ``fieldnames`` if provided, otherwise inferred
    from the keys of the first buffered record. Calling :meth:`close` (or
    :meth:`flush`) forces a final write of any remaining records.

    Args:
        filepath: Path to the CSV file to write to.
        encoding: Text encoding for the file (default ``"utf-8"``).
        fieldnames: Explicit column names. If omitted, headers are inferred
            from the first saved record.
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

        # Header is written on first flush, unless the file already exists
        # and contains data (avoid duplicate headers on re-run).
        self._header_written = (
            os.path.exists(filepath)
            and os.path.getsize(filepath) > 0
        )

        super().__init__(
            formatter=format_csv_row,
            flush_size=flush_size,
        )

    def _serialize_buffer(self, rows: list[dict[str, Any]]) -> str:
        """Serialize a list of row dicts to a CSV string (header + rows)."""
        buffer = io.StringIO()

        # Determine fieldnames: use constructor-provided or infer from rows.
        fieldnames = self._fieldnames
        if fieldnames is None:
            if not rows:
                return ""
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

    async def _flush_locked(self, rows: list[Any]) -> None:
        """Write buffered rows to disk (called with _lock held)."""
        if not rows:
            return
        csv_content = self._serialize_buffer(rows)  # type: ignore[arg-type]
        async with aiofiles.open(
            self.filepath, mode="a", encoding=self.encoding, newline=""
        ) as f:
            await f.write(csv_content)
