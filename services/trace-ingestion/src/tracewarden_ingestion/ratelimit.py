"""Per-tenant rate limiting.

``TokenBucketLimiter`` is an in-process implementation (thread-safe). For a
multi-replica deployment the same interface is backed by Redis - the
platform architecture already provisions Redis for the API; see
``RedisLimiterSeam`` below for the contract to implement.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
    retry_after: int | None = None

    def headers(self) -> dict[str, str]:
        out = {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(max(self.remaining, 0)),
            "RateLimit-Reset": str(self.reset_seconds),
        }
        if self.retry_after is not None:
            out["Retry-After"] = str(self.retry_after)
        return out


class RateLimiter(Protocol):
    def check(self, tenant_id: str, cost: int = 1) -> RateDecision: ...


class _Bucket:
    __slots__ = ("tokens", "last")

    def __init__(self, tokens: float, last: float):
        self.tokens = tokens
        self.last = last


class TokenBucketLimiter:
    """Refill rate = per_minute/60 tokens/s, capacity = per_minute + burst."""

    def __init__(self, per_minute: int = 120, burst: int = 40, clock=time.monotonic):
        if per_minute <= 0:
            raise ValueError("per_minute must be positive")
        self.per_minute = per_minute
        self.capacity = per_minute + max(burst, 0)
        self.rate = per_minute / 60.0
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def check(self, tenant_id: str, cost: int = 1) -> RateDecision:
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(tenant_id)
            if bucket is None:
                bucket = _Bucket(tokens=float(self.capacity), last=now)
                self._buckets[tenant_id] = bucket
            elapsed = max(now - bucket.last, 0.0)
            bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.rate)
            bucket.last = now
            if bucket.tokens >= cost:
                bucket.tokens -= cost
                allowed = True
                retry = None
            else:
                allowed = False
                deficit = cost - bucket.tokens
                retry = max(1, int(deficit / self.rate) + 1)
            remaining = int(bucket.tokens)
        reset = max(1, int((self.capacity - remaining) / self.rate))
        return RateDecision(
            allowed=allowed,
            limit=self.per_minute,
            remaining=max(remaining, 0),
            reset_seconds=reset,
            retry_after=retry,
        )


class RedisLimiterSeam:
    """Documented seam: implement ``check`` with an atomic Redis script.

    Contract: ``check(tenant, cost)`` returns the same RateDecision. Use a
    Lua script performing refill + decrement atomically on a hash key
    ``rl:{tenant}`` holding ``tokens`` and ``ts``, with the bucket's
    capacity/rate configured identically to TokenBucketLimiter, so limits
    are consistent across replicas.
    """

    def check(self, tenant_id: str, cost: int = 1) -> RateDecision:  # pragma: no cover - seam
        raise NotImplementedError("wire a Redis client (see class docstring)")
