"""Thread-safe in-memory sliding-window rate limiter for FastAPI endpoints."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import threading
import time

from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.dependencies import get_current_user
from app.models import User


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int
    reset_seconds: int


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter keyed by scope + identifier."""

    def __init__(self, prune_threshold: int = 1024) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._max_windows: dict[str, int] = {}
        self._prune_threshold = prune_threshold

    def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            self._max_windows[key] = max(self._max_windows.get(key, window_seconds), window_seconds)
            if len(self._buckets) >= self._prune_threshold:
                self._prune_expired(now)

            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                oldest = bucket[0]
                wait = max(1, math.ceil((oldest + window_seconds) - now))
                return RateLimitResult(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=wait,
                    reset_seconds=wait,
                )

            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            oldest = bucket[0]
            reset = max(1, math.ceil((oldest + window_seconds) - now))
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=remaining,
                retry_after_seconds=0,
                reset_seconds=reset,
            )

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._max_windows.clear()

    def _prune_expired(self, now: float) -> None:
        expired_keys: list[str] = []
        for key, bucket in self._buckets.items():
            window = self._max_windows.get(key, 60)
            cutoff = now - window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                expired_keys.append(key)
        for key in expired_keys:
            self._buckets.pop(key, None)
            self._max_windows.pop(key, None)


rate_limiter = SlidingWindowRateLimiter()


def reset_rate_limiter() -> None:
    """Clear all in-memory rate-limit buckets (used by tests)."""
    rate_limiter.reset()


def get_client_ip(request: Request) -> str:
    """Extract client IP, trusting X-Forwarded-For only when explicitly enabled."""
    if settings.trust_proxy_headers:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_limit(key: str, limit: int, window_seconds: int) -> None:
    if not settings.rate_limit_enabled:
        return

    result = rate_limiter.check(key=key, limit=limit, window_seconds=window_seconds)
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Too many requests. Please try again in "
                f"{result.retry_after_seconds} seconds."
            ),
            headers={
                "Retry-After": str(result.retry_after_seconds),
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(result.reset_seconds),
            },
        )


def rate_limit_login(request: Request) -> None:
    client_ip = get_client_ip(request)
    _enforce_limit(
        key=f"auth_login:{client_ip}",
        limit=settings.rate_limit_login_max_requests,
        window_seconds=settings.rate_limit_login_window_seconds,
    )


def rate_limit_register(request: Request) -> None:
    client_ip = get_client_ip(request)
    _enforce_limit(
        key=f"auth_register:{client_ip}",
        limit=settings.rate_limit_register_max_requests,
        window_seconds=settings.rate_limit_register_window_seconds,
    )


def rate_limit_evaluate(current_user: User = Depends(get_current_user)) -> None:
    _enforce_limit(
        key=f"evaluate:{current_user.id}",
        limit=settings.rate_limit_evaluate_max_requests,
        window_seconds=settings.rate_limit_evaluate_window_seconds,
    )
