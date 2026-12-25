import asyncio
import json
from typing import Any

import asyncpg

from ..logger import error_logger
from .data_storage import DataStorage

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

class PostgreSQLStorage(DataStorage):
    """Asynchronous PostgreSQL storage for crawled page data.

    Uses :mod:`asyncpg` with a connection pool for non-blocking database
    access. On :meth:`init_db`, creates a table matching the
    :class:`src.storage.models.CrawlResult` structure plus indexes on
    ``url`` and ``crawled_at`` for fast lookups.

    Writes are buffered and flushed in batches when the buffer reaches
    :attr:`batch_size` records or when :meth:`close` is called.

    Args:
        host: PostgreSQL server host.
        port: PostgreSQL server port.
        database: Database name.
        user: Database user.
        password: Database user password.
        table_name: Name of the table to use (default ``"crawl_results"``).
        batch_size: Number of records to buffer before flushing (default 100).
    """

    def __init__(
        self,
        host: str,
        port: int,
        database: str,
        user: str,
        password: str,
        table_name: str = "crawl_results",
        batch_size: int = 100,
    ) -> None:
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.password = password
        self.table_name = table_name
        self.batch_size = max(1, batch_size)

        self._pool: asyncpg.Pool | None = None
        self._batch: list[dict[str, Any]] = []
        self._batch_lock = asyncio.Lock()
        self._initialized = False
        self._init_lock = asyncio.Lock()

    async def _ensure_pool(self) -> None:
        """Lazily create the connection pool."""
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                min_size=1,
                max_size=10,
            )

    async def init_db(self) -> None:
        """Create the crawl results table and indexes if they do not exist."""
        async with self._init_lock:
            if self._initialized:
                return
            await self._ensure_pool()
            assert self._pool is not None
            async with self._pool.acquire() as conn:
                await conn.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self.table_name} (
                        id SERIAL PRIMARY KEY,
                        url TEXT NOT NULL,
                        title TEXT,
                        text TEXT,
                        links TEXT[],
                        metadata JSONB,
                        crawled_at TIMESTAMP WITH TIME ZONE,
                        status_code INTEGER,
                        content_type TEXT,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                    )
                    """
                )
                await conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_url "
                    f"ON {self.table_name} (url)"
                )
                await conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_crawled_at "
                    f"ON {self.table_name} (crawled_at)"
                )
            self._initialized = True

    async def save(self, data: dict[str, Any]) -> None:
        """Save a single data record to PostgreSQL.

        Records are buffered and inserted in batches of :attr:`batch_size`.
        The table schema is initialized before the first write. If the
        database is unavailable or an insert fails, the error is logged
        and execution continues — the crawler is not interrupted.

        Args:
            data: A dictionary containing the crawled page data.
        """
        try:
            await self.init_db()
            await self._ensure_pool()
            async with self._batch_lock:
                self._batch.append(data)
                if len(self._batch) >= self.batch_size:
                    await self._flush_batch()
        except Exception as exc:
            error_logger.error(
                "PostgreSQLStorage: failed to save data for %s: %s",
                data.get("url", "<unknown>"),
                exc,
            )

    async def _flush_batch(self) -> None:
        """Insert all buffered records in a single batch (caller holds _batch_lock)."""
        if not self._batch or self._pool is None:
            return

        batch = self._batch
        self._batch = []

        try:
            assert self._pool is not None
            async with self._pool.acquire() as conn:
                await conn.executemany(
                    f"""
                    INSERT INTO {self.table_name}
                        (
                        url, title, text, links, metadata,
                        crawled_at, status_code, content_type
                        )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    """,
                    [
                        (
                            row.get("url"),
                            row.get("title"),
                            row.get("text"),
                            row.get("links", []),
                            json.dumps(row.get("metadata", {}), ensure_ascii=False)
                            if row.get("metadata") is not None
                            else None,
                            row.get("crawled_at"),
                            row.get("status_code"),
                            row.get("content_type"),
                        )
                        for row in batch
                    ],
                )
        except Exception as exc:
            error_logger.error(
                "PostgreSQLStorage: batch insert of %d records failed: %s",
                len(batch),
                exc,
            )
            # Re-queue the failed batch so it can be retried on next save.
            # Caller already holds _batch_lock, so do not acquire it again.
            self._batch = batch + self._batch

    async def close(self) -> None:
        """Flush any remaining buffered records and close the connection pool."""
        try:
            async with self._batch_lock:
                if self._batch:
                    await self._flush_batch()
        except Exception as exc:
            error_logger.error(
                "PostgreSQLStorage: failed to flush batch on close: %s", exc
                )

        if self._pool is not None:
            await self._pool.close()
            self._pool = None
