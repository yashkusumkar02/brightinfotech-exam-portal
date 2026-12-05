"""In-memory sliding-window rate limiter middleware for sensitive endpoints."""

from collections import defaultdict, deque
import time
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """Simple per-IP sliding window rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_override: int | None = None) -> None:
        now = time.monotonic()
        limit = limit_override or self.max_requests
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(bucket_name: str, limit_per_minute: int | None = None):
    """Create a FastAPI dependency that enforces per-client IP rate limits."""

    def _dependency(request: Request) -> None:
        settings = get_settings()
        if settings.APP_ENV == "test":
            return
        forwarded_for = request.headers.get("x-forwarded-for", "")
        client_host = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else (request.client.host if request.client else "unknown")
        )
        key = f"{bucket_name}:{client_host}"
        rate_limiter.check(key, limit_override=limit_per_minute or settings.RATE_LIMIT_PER_MINUTE)

    return _dependency
