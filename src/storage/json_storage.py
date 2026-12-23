"""JSON Lines (JSONL) storage backend using :mod:`aiofiles`.

Writes one JSON object per line to a file, appending asynchronously. Each
:meth:`save` call opens the file in append mode, writes a single formatted
JSON line, and closes the file — keeping writes non-blocking and safe for
concurrent use.
"""

import json
from typing import Any

import aiofiles

from ..logger import error_logger
from .data_storage import DataStorage


class JSONStorage(DataStorage):
    """Asynchronous JSON Lines (JSONL) storage.

    Appends each crawled page as a single JSON object per line. Uses
    :mod:`aiofiles` for non-blocking file I/O. The file is opened and closed
    on every :meth:`save` call, which keeps the implementation simple and
    safe for concurrent access without requiring explicit locking.

    Args:
        filepath: Path to the JSONL file to write to.
        indent: Indentation for ``json.dumps`` formatted output. Use ``None``
            for compact single-line output.
        ensure_ascii: Passed to ``json.dumps``; when ``False``, non-ASCII
            characters are written as-is.
    """

    def __init__(
        self,
        filepath: str,
        indent: int | None = 2,
        ensure_ascii: bool = False,
    ) -> None:
        self.filepath = filepath
        self.indent = indent
        self.ensure_ascii = ensure_ascii

    async def save(self, data: dict[str, Any]) -> None:
        """Append a single data record as a JSON line to the file.

        If writing fails, the error is logged and execution continues — the
        crawler is not interrupted by storage failures.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:
            line = json.dumps(
                data,
                indent=self.indent,
                ensure_ascii=self.ensure_ascii,
            )
            async with aiofiles.open(self.filepath, mode="a", encoding="utf-8") as f:
                await f.write(line + "\n")
        except Exception as exc:  # noqa: BLE001 — storage errors must not crash the crawler
            error_logger.error(
                "JSONStorage: failed to save data for %s: %s",
                data.get("url", "<unknown>"),
                exc,
            )

    async def close(self) -> None:
        """No-op for JSONStorage.

        Files are opened and closed per :meth:`save` call, so there are no
        persistent resources to release. This method exists to satisfy the
        :class:`DataStorage` interface.
        """
