import json
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings


class TokenBucket:
    """Classic token bucket: `capacity` tokens max, refilled continuously at
    `refill_rate` tokens/second. One bucket per client IP."""

    def __init__(self, capacity: int, refill_rate: float) -> None:
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = float(capacity)
        self.last_refill = time.monotonic()

    def allow(self) -> bool:
        now = time.monotonic()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """Per-IP token bucket rate limiter. Buckets live in-process (POC
    scope — a multi-instance deployment would need this in Redis instead)."""

    def __init__(
        self,
        app: object,
        capacity: int = settings.rate_limit_capacity,
        refill_rate: float = settings.rate_limit_refill_per_sec,
    ) -> None:
        super().__init__(app)
        self.capacity = capacity
        self.refill_rate = refill_rate
        self._buckets: dict[str, TokenBucket] = {}

    def _bucket_for(self, client_ip: str) -> TokenBucket:
        if client_ip not in self._buckets:
            self._buckets[client_ip] = TokenBucket(self.capacity, self.refill_rate)
        return self._buckets[client_ip]

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        if not self._bucket_for(client_ip).allow():
            return Response(
                content=json.dumps({"detail": "Too many requests, please slow down."}),
                status_code=429,
                media_type="application/json",
            )
        return await call_next(request)
