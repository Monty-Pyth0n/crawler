class CrawlerError(Exception):
    """Base exception for crawler errors."""
    pass


class NetworkError(CrawlerError):
    """Network error (aiohttp.ClientError, connection refused, DNS)."""
    pass


class HttpError(CrawlerError):
    """HTTP-error (aiohttp.ClientResponseError, 4xx/5xx)."""
    pass


class TransientError(HttpError):
    """Temporary error that may succeed on retry (timeouts, 503, 429)."""
    pass


class CrawlerTimeoutError(TransientError):
    """Request timeout (asyncio.TimeoutError) — treated as transient/retryable."""
    pass


class PermanentError(HttpError):
    """Permanent error that should not be retried (404, 403, 401)."""
    pass


class ParseError(CrawlerError):
    """Error raised when parsing response content fails."""
    pass


class CircuitBreakerOpenError(CrawlerError):
    """Raised when a request is rejected because the circuit breaker is open."""
    pass
