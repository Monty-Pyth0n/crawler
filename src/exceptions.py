class CrawlerError(Exception):
    """Base exception for crawler errors."""
    pass


class NetworkError(CrawlerError):
    """Network error (aiohttp.ClientError)."""
    pass


class CrawlerTimeoutError(CrawlerError):
    """Request timeout (asyncio.TimeoutError)."""
    pass


class HttpError(CrawlerError):
    """HTTP-ошибка (aiohttp.ClientResponseError, 4xx/5xx)."""
    pass
