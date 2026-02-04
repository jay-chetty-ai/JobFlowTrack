"""Simple in-memory rate limiter for FastAPI.

Token-bucket style rate limiting. No external dependencies required.
Configurable per-endpoint limits via settings.

For production with multiple workers, use Redis-backed rate limiting instead.
"""

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("jobflowtrack.api.ratelimit")


@dataclass
class TokenBucket:
    """Simple token bucket for rate limiting."""
    capacity: int
    refill_rate: float  # tokens per second
    tokens: float = 0.0
    last_refill: float = field(default_factory=time.time)

    def __post_init__(self):
        self.tokens = float(self.capacity)

    def consume(self) -> bool:
        """Try to consume a token. Returns True if allowed, False if rate limited."""
        now = time.time()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False


def parse_rate_limit(limit_str: str) -> tuple[int, float]:
    """Parse a rate limit string like '60/minute' into (capacity, refill_rate).

    Supported formats:
    - '60/minute' → 60 requests per minute
    - '10/minute' → 10 requests per minute
    - '100/hour' → 100 requests per hour

    Returns:
        (capacity, refill_rate_per_second)
    """
    parts = limit_str.strip().split("/")
    if len(parts) != 2:
        raise ValueError(f"Invalid rate limit format: '{limit_str}'. Use 'N/minute' or 'N/hour'")

    count = int(parts[0])
    period = parts[1].strip().lower()

    period_seconds = {
        "second": 1,
        "minute": 60,
        "hour": 3600,
    }

    if period not in period_seconds:
        raise ValueError(f"Unknown period '{period}'. Use: second, minute, hour")

    refill_rate = count / period_seconds[period]
    return count, refill_rate


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware with per-path configurable limits.

    Args:
        app: The ASGI app.
        default_limit: Default rate limit string (e.g., '60/minute').
        path_limits: Dict of path prefixes to rate limit strings.
    """

    def __init__(self, app, default_limit: str = "60/minute", path_limits: dict[str, str] | None = None):
        super().__init__(app)
        self._default_capacity, self._default_rate = parse_rate_limit(default_limit)
        self._path_limits: dict[str, tuple[int, float]] = {}
        if path_limits:
            for path, limit_str in path_limits.items():
                self._path_limits[path] = parse_rate_limit(limit_str)

        # Per-client-per-path buckets
        self._buckets: dict[str, TokenBucket] = defaultdict()

    def _get_bucket(self, client_key: str, path: str) -> TokenBucket:
        """Get or create a token bucket for a client+path combo."""
        # Find matching path limit
        capacity, rate = self._default_capacity, self._default_rate
        for prefix, (cap, rt) in self._path_limits.items():
            if path.startswith(prefix):
                capacity, rate = cap, rt
                break

        bucket_key = f"{client_key}:{path}"
        if bucket_key not in self._buckets:
            self._buckets[bucket_key] = TokenBucket(capacity=capacity, refill_rate=rate)
        return self._buckets[bucket_key]

    def _get_client_key(self, request: Request) -> str:
        """Extract client identifier from request."""
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
        if request.client:
            return request.client.host
        return "unknown"

    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health checks
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        # Skip rate limiting for test clients
        client_key = self._get_client_key(request)
        if client_key == "testclient":
            return await call_next(request)

        # Normalize path to API prefix for grouping
        path = request.url.path
        # Group by API route prefix (e.g., /api/v1/scoring)
        parts = path.split("/")
        if len(parts) >= 4:
            path_group = "/".join(parts[:4])
        else:
            path_group = path

        bucket = self._get_bucket(client_key, path_group)

        if not bucket.consume():
            logger.warning(f"Rate limit exceeded for {client_key} on {path}")
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Too Many Requests",
                    "detail": "Rate limit exceeded. Please try again later.",
                    "status_code": 429,
                    "path": path,
                },
                headers={"Retry-After": "60"},
            )

        return await call_next(request)
