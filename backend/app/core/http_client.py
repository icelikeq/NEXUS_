import logging
import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

def should_retry_request(retry_state):
    """
    Predicate to determine if a request should be retried.
    Only retries GET and HEAD methods for transient network errors 
    or 5xx server status codes.
    """
    if not retry_state.outcome.failed:
        return False

    exception = retry_state.outcome.exception()
    # The request object is the first positional argument of _handle_async_request_internal
    request = retry_state.args[0]

    # 1. Enforce method-based retry policy (Idempotency)
    if request.method not in ["GET", "HEAD"]:
        return False

    # 2. Check for retryable exception types
    if isinstance(exception, httpx.RequestError):
        return True
    if isinstance(exception, httpx.HTTPStatusError):
        # Only retry server errors (5xx), never client errors (4xx)
        return 500 <= exception.response.status_code < 600

    return False

def log_retry_with_url(retry_state):
    """
    Custom tenacity before_sleep callback to include request URL in logs.
    """
    # Extract the request from the first positional argument of the wrapped method
    request = retry_state.args[0] if retry_state.args else None
    url = str(request.url) if request and hasattr(request, 'url') else "Unknown URL"
    
    logger.warning(
        f"Retrying request to {url} (attempt {retry_state.attempt_number}) "
        f"in {retry_state.idle_for:.2f}s due to: {retry_state.outcome.exception()}"
    )

class RetryTransport(httpx.AsyncBaseTransport):
    """
    A custom httpx transport that adds retry logic for transient errors.
    Retries on httpx.RequestError (network issues) and 5xx HTTPStatusError (server errors).
    """
    def __init__(self, wrapped_transport: httpx.AsyncBaseTransport, max_attempts: int = 3, initial_wait: float = 1.0, max_wait: float = 10.0):
        self.wrapped_transport = wrapped_transport
        self.retry_decorator = retry(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=initial_wait, min=initial_wait, max=max_wait),
            retry=should_retry_request,
            before_sleep=log_retry_with_url,
            reraise=True,
        )
        self._handle_async_request_with_retry = self.retry_decorator(self._handle_async_request_internal)

    async def _handle_async_request_internal(self, request: httpx.Request) -> httpx.Response:
        response = await self.wrapped_transport.handle_async_request(request)
        try:
            response.raise_for_status() # Raises HTTPStatusError for 4xx/5xx responses
            return response
        except httpx.HTTPStatusError as e:
            if 500 <= e.response.status_code < 600: # Only retry for server errors (5xx)
                raise # Re-raise to trigger tenacity retry
            raise # Re-raise for client errors (4xx), no retry
        except httpx.RequestError: # Retry for network errors
            raise

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Public method to handle the request with retry logic."""
        return await self._handle_async_request_with_retry(request)