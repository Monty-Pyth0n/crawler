class CrawlerError(Exception):
    """Base exception for crawler errors."""
    pass


class NetworkError(CrawlerError):
    """Network error (aiohttp.ClientError, connection refused, DNS)."""
    pass


class CrawlerTimeoutError(CrawlerError):
    """Request timeout (asyncio.TimeoutError)."""
    pass


class HttpError(CrawlerError):
    """HTTP-error (aiohttp.ClientResponseError, 4xx/5xx)."""
    pass


class TransientError(CrawlerError):
    """Temporary error that may succeed on retry (timeouts, 503, 429)."""
    pass


class PermanentError(CrawlerError):
    """Permanent error that should not be retried (404, 403, 401)."""
    pass


class ParseError(CrawlerError):
    """Error raised when parsing response content fails."""
    pass
