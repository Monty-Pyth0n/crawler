import asyncio
import ssl
from typing import Any

import aiohttp

from ..exceptions import (
    CrawlerError,
    CrawlerTimeoutError,
    HttpError,
    NetworkError,
    PermanentError,
    TransientError,
)
from ..logger import crawler_logger
from .retry_strategy import RetryStrategy

# ======================================
# Day 5: Error Handling and Automatic Retries
# ======================================

# HTTP status codes that are transient (retryable)
_TRANSIENT_STATUS_CODES = frozenset({429, 500, 503})

# HTTP status codes that are permanent (not retryable)
_PERMANENT_STATUS_CODES = frozenset({401, 403, 404})


class HttpClient:
    """Asynchronous HTTP client with status-code-aware error handling.

    Wraps ``aiohttp.ClientSession`` and classifies HTTP responses by status
    code, raising the appropriate exception type:

    - 429, 500, 503 -> :class:`TransientError` (retryable)
    - 401, 403, 404 -> :class:`PermanentError` (not retryable)
    - other 4xx/5xx -> :class:`HttpError`

    An optional :class:`RetryStrategy` can be supplied to automatically retry
    transient errors with exponential backoff.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        retry_strategy: RetryStrategy | None = None,
        timeout: aiohttp.ClientTimeout | None = None,
        ssl_context: ssl.SSLContext | None = None,
        connector_limit: int = 100,
    ) -> None:
        self._session: aiohttp.ClientSession | None = session
        self._owns_session = session is None
        self.retry_strategy: RetryStrategy | None = retry_strategy
        self._timeout = timeout or aiohttp.ClientTimeout(
            connect=10,
            sock_read=10,
            total=30,
        )
        self._ssl_context = ssl_context
        self._connector_limit = connector_limit

    async def get_session(self) -> aiohttp.ClientSession:
        """Return the session, creating one if necessary."""
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(
                limit=self._connector_limit,
                ssl=self._ssl_context if self._ssl_context is not None else False,
            )
            self._session = aiohttp.ClientSession(
                timeout=self._timeout,
                connector=connector,
            )
        return self._session

    @staticmethod
    def _classify_response(status: int) -> type[CrawlerError]:
        """Map an HTTP status code to the appropriate exception class."""
        if status in _TRANSIENT_STATUS_CODES:
            return TransientError
        if status in _PERMANENT_STATUS_CODES:
            return PermanentError
        return HttpError

    async def _request_once(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> tuple[str, int, str]:
        """Perform a single HTTP request and return (text, status, content_type).

        Raises:
            TransientError: for retryable status codes (429, 500, 503).
            PermanentError: for permanent status codes (401, 403, 404).
            HttpError: for other 4xx/5xx status codes.
            CrawlerTimeoutError: on timeout.
            NetworkError: on network-level failure.
        """
        session = await self.get_session()
        try:
            async with session.request(method, url, **kwargs) as response:
                headers = getattr(response, "headers", {}) or {}
                content_type = headers.get("Content-Type", "")

                if response.status >= 400:
                    exc_class = self._classify_response(response.status)
                    body = await response.text()
                    raise exc_class(
                        f"HTTP {response.status} for {url}: {body}"
                    )
                return (
                    await response.text(),
                    response.status,
                    content_type
                )
        except asyncio.TimeoutError as exc:
            crawler_logger.error(f"Timeout for {url}: {type(exc).__name__}")
            raise CrawlerTimeoutError(f"Timeout for {url}: {exc}") from exc
        except aiohttp.ClientError as exc:
            crawler_logger.error(f"Network error for {url}: {type(exc).__name__}")
            raise NetworkError(f"Network error for {url}: {exc}") from exc

    async def request(
        self,
        method: str,
        url: str,
        with_info: bool = False,
        **kwargs: Any,
    ) -> str | tuple[str, int, str]:
        """Perform an HTTP request and return body, status, and content-type.

        If a :class:`RetryStrategy` is configured, transient errors are
        retried according to the strategy. Permanent errors are raised
        immediately without retry.

        Args:
            method: HTTP method (e.g. ``"GET"``, ``"POST"``).
            url: Target URL.
            with_info: Result format (default=False — return only HTML)
            **kwargs: Additional arguments passed to ``session.request``.

        Returns:
            ``response_text``
            or a tuple of ``(response_text, status_code, content_type)``.

        Raises:
            CrawlerError: On HTTP error, timeout, or network failure.
        """

        attempt = 0
        base_connect = (
            self._timeout.connect if self._timeout.connect is not None else 10
        )
        base_sock_read = (
            self._timeout.sock_read if self._timeout.sock_read is not None else 10
        )
        base_total = (
            self._timeout.total if self._timeout.total is not None else 30
        )

        async def _single_request(**inner_kwargs: Any) -> tuple[str, int, str]:
            """Perform a single HTTP request, applying retry logic if configured."""
            nonlocal attempt
            merged = dict(kwargs)
            merged.update(inner_kwargs)
            if attempt > 0:
                # Increase timeout on each retry to allow slow responses
                # more time to complete on subsequent attempts.
                merged["timeout"] = aiohttp.ClientTimeout(
                    connect=base_connect + (attempt * 10),
                    sock_read=base_sock_read + (attempt * 10),
                    total=base_total + (attempt * 30),
                )
            attempt += 1
            return await self._request_once(method, url, **merged)

        if self.retry_strategy is None:
            return await _single_request()
        else:
            # (response_text, status_code, content_type)
            result = await self.retry_strategy.execute_with_retry(
                _single_request, url=url
            )

        return result if with_info else result[0]

    async def get(
            self,
            url: str,
            with_info: bool = False,
            **kwargs: Any,
    ) -> str | tuple[str, int, str]:
        """Perform a GET request and return body, status, and content-type.

        Args:
            url: Target URL.
            with_info: Result format (default=False — return only HTML)
            **kwargs: Additional arguments passed to ``session.request``.

        Returns:
            ``response_text``
            or a tuple of ``(response_text, status_code, content_type)``.
        """
        return await self.request("GET", url, with_info=with_info, **kwargs)


    async def close(self) -> None:
        """Close the underlying session if this client owns it."""
        if (
            self._owns_session
            and self._session is not None
            and not self._session.closed
        ):
            await self._session.close()
            self._session = None
