import aiofiles

from ..utilis import format_json_line
from .data_storage import BufferedDataStorage

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

class JSONStorage(BufferedDataStorage):
    """Asynchronous JSON Lines (JSONL) storage that appends one object per line.

    Records are buffered in memory and flushed to disk in batches once the
    buffer reaches :attr:`flush_size`. Each record is serialized as a single
    compact JSON object followed by a newline, so the file remains valid JSONL.
    :meth:`close` / :meth:`flush` force a final write of remaining records.

    Args:
        filepath: Path to the JSONL file to write to.
        ensure_ascii: Passed to ``json.dumps``; when ``False`` (default),
            non-ASCII characters are written as-is.
        indent: Indentation for pretty-printed JSON output. Use ``None``
            (default) for compact single-line output.
        flush_size: Number of records to buffer before flushing to disk
            (default 100).
    """

    def __init__(
        self,
        filepath: str,
        ensure_ascii: bool = False,
        indent: int | None = None,
        flush_size: int = 100,
    ) -> None:
        self.filepath = filepath
        self.ensure_ascii = ensure_ascii
        self.indent = indent

        def _formatter(data: dict) -> str:
            return format_json_line(
                data,
                ensure_ascii=ensure_ascii,
                indent=indent,
            )

        super().__init__(
            formatter=_formatter,
            flush_size=flush_size,
        )

    async def _flush_locked(self, lines: list[str]) -> None:
        """Write a list of JSON lines to disk (called with _lock held)."""
        if not lines:
            return
        content = "".join(lines)
        async with aiofiles.open(self.filepath, mode="a", encoding="utf-8") as f:
            await f.write(content)
