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
    automatically on the first :meth:`save` call based on the keys of the
    first data record. Subsequent rows use the same column order.

    Args:
        filepath: Path to the CSV file to write to.
        encoding: Text encoding for the file (default ``"utf-8"``).
        fieldnames: Optional explicit list of column names. If not provided,
            headers are inferred from the first saved record.
    """

    def __init__(
        self,
        filepath: str,
        encoding: str = "utf-8",
        fieldnames: list[str] | None = None,
    ) -> None:
        self.filepath = filepath
        self.encoding = encoding
        self._fieldnames = list(fieldnames) if fieldnames is not None else None
        # Header is written on first save unless fieldnames were provided AND
        # the file already exists with a header. We track whether we have
        # written the header to the current file.
        self._header_written = False
        self._lock = asyncio.Lock()

    async def save(self, data: dict[str, Any]) -> None:
        """Append a single data record as a CSV row.

        On the first call, writes a header row derived from the data keys
        (or from ``fieldnames`` if provided). Special characters are
        properly escaped by :mod:`csv.writer`.

        If writing fails, the error is logged and execution continues — the
        crawler is not interrupted by storage failures.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:
            # Serialize to CSV in memory first, then write via aiofiles.
            buffer = io.StringIO()
            writer = csv.DictWriter(
                buffer,
                fieldnames=self._fieldnames or list(data.keys()),
                extrasaction="ignore",
            )

            async with self._lock:
                if not self._header_written:
                    # Determine fieldnames: use constructor-provided values
                    # or infer from the first record.
                    if self._fieldnames is None:
                        self._fieldnames = list(data.keys())
                    writer.fieldnames = self._fieldnames
                    writer.writeheader()
                    self._header_written = True

                writer.writerow(data)
                csv_content = buffer.getvalue()

            async with aiofiles.open(
                self.filepath, mode="a", encoding=self.encoding, newline=""
            ) as f:
                await f.write(csv_content)
        except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
            error_logger.error(
                "CSVStorage: failed to save data for %s: %s",
                data.get("url", "<unknown>"),
                exc,
            )

    async def close(self) -> None:
        """No-op for CSVStorage.

        Files are opened and closed per :meth:`save` call, so there are no
        persistent resources to release. This method exists to satisfy the
        :class:`DataStorage` interface.
        """
