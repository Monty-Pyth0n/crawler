"""Abstract base class for data storage backends.

Defines the interface that all storage implementations (JSON, CSV, SQLite,
etc.) must follow. Concrete subclasses implement :meth:`save` and
:meth:`close` for their specific storage format.
"""

from abc import ABC, abstractmethod
from typing import Any


class DataStorage(ABC):
    """Abstract base class for asynchronous data storage.

    Subclasses must implement :meth:`save` and :meth:`close`. The class is
    designed to be passed to :class:`AsyncCrawler` so that crawled pages can
    be persisted asynchronously without blocking the main event loop.
    """

    @abstractmethod
    async def save(self, data: dict[str, Any]) -> None:
        """Save a single data record to the storage backend.

        Args:
            data: A dictionary containing the crawled page data (e.g. a
                :class:`src.storage.models.CrawlResult` compatible dict).
        """

    @abstractmethod
    async def close(self) -> None:
        """Close any resources held by the storage backend.

        Called when the crawler is shutting down to flush buffers, close
        file handles, or release database connections.
        """
