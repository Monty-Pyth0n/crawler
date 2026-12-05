class CrawlerError(Exception):
    """Base exception for crawler errors."""


class NetworkError(CrawlerError):
    """Network error (aiohttp.ClientError)."""


class TimeoutError(CrawlerError):
    """Request timeout (asyncio.TimeoutError)."""


class HttpError(CrawlerError):
    """HTTP-ошибка (aiohttp.ClientResponseError, 4xx/5xx)."""
