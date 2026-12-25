import asyncio
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from ..logger import error_logger
from . import _MAX_WRITE_RETRIES, _WRITE_RETRY_DELAY

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

class DataStorage(ABC):
    """Abstract contract for asynchronous data storage backends.

    Defines the minimal interface a storage must provide to be passed to
    :class:`AsyncCrawler`: persist a single record and release resources on
    shutdown. Implementations must not block the event loop.

    Concrete backends (file-based, database, in-memory) may share code via
    :class:`BufferedDataStorage`, but are not required to.
    """

    @abstractmethod
    async def save(self, data: dict[str, Any]) -> None:
        """Save a single data record to the storage backend.
            Args:
                data: A dictionary containing the crawled page data.
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close any resources held by the storage backend.

        Called when the crawler is shutting down to flush buffers, close
        file handles, or release database connections.
        """
        pass


class BufferedDataStorage(DataStorage):
    """Base class for storages that batch records in memory before writing.

    Provides the shared ``formatter → buffer → retry/flush`` pipeline used by
    file-based backends (JSON, CSV). Subclasses only need to:

    * pass a ``formatter`` (and optionally ``flush_size``) to ``__init__``;
    * implement :meth:`_flush_locked`, which receives a prepared batch and
      writes it to the underlying sink.

    ``save()``, :meth:`flush`, and :meth:`close` are inherited unchanged.
    Database backends with different batching semantics can subclass
    :class:`DataStorage` directly instead.
    """

    def __init__(
        self,
        *,
        formatter: Callable[[dict[str, Any]], Any] | None = None,
        flush_size: int = 100,
    ) -> None:
        self._formatter = formatter
        self.flush_size = max(1, flush_size)
        self._buffer: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()


    async def save(self, data: dict[str, Any]) -> None:
        """Append a single data record to the buffer.

        The record is first passed through ``self._formatter`` so subclasses
        don't need to override ``save`` — they only supply a formatter to
        ``__init__``.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:

            item = self._formatter(data) if self._formatter else data

            async with self._lock:
                self._buffer.append(item)
                should_flush = len(self._buffer) >= self.flush_size
                buffer_to_flush = list(self._buffer) if should_flush else None

            if buffer_to_flush is not None:
                await self._flush_with_retry(buffer_to_flush)
                # Only clear the buffer after a successful write.
                async with self._lock:
                    # Remove the flushed lines from the front of the buffer.
                    del self._buffer[: len(buffer_to_flush)]
        except Exception as exc:
            error_logger.error(
                "%s: failed to save data for %s: %s",
                type(self).__name__,
                data.get("url", "<unknown>"),
                exc,
            )

    async def _flush_locked(self, rows: list[Any]) -> None:
        """Write buffered rows to disk (called with the subclass lock held).

        Subclasses that use the common retry/flush logic implement the
        actual serialization and write logic here. File-based storages
        (JSON, CSV) override this; database storages (PostgreSQL) use
        their own batch-flush logic instead.
        """
        raise NotImplementedError(
            "Subclass must implement _flush_locked() if using common flush logic"
        )

    async def _flush_with_retry(self, rows: list[Any]) -> None:
        """Write rows to disk with limited retries on failure.

        Provides a common retry strategy (3 attempts with increasing delay)
        for file-based storages. Subclasses that need different retry
        behaviour can override this method.
        """
        last_exc: Exception | None = None
        for attempt in range(_MAX_WRITE_RETRIES):
            try:
                await self._flush_locked(rows)
                return
            except Exception as exc:
                last_exc = exc
                if attempt < _MAX_WRITE_RETRIES - 1:
                    await asyncio.sleep(_WRITE_RETRY_DELAY * (attempt + 1))
        if last_exc is not None:
            raise last_exc

    async def flush(self) -> None:
        """Flush any buffered records to disk immediately."""
        async with self._lock:
            buffer_to_flush = self._buffer
            self._buffer = []
        if buffer_to_flush:
            try:
                await self._flush_with_retry(buffer_to_flush)
            except Exception as exc:
                error_logger.error(
                    "%s: failed to flush buffer: %s",
                    type(self).__name__,
                    exc,
                )

    async def close(self) -> None:
        """Close any resources held by the storage backend.

        Default implementation flushes remaining buffered records.
        Subclasses with additional resources (e.g. DB pools) should override
        and call ``await super().close()`` before releasing their resources.
        """
        await self.flush()
