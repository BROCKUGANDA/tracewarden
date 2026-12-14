"""Per-tenant token-bucket rate limiting with memory and Redis backends."""

from __future__ import annotations

import hashlib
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


class RateLimiterUnavailable(RuntimeError):
    """The shared limiter could not make a safe allow/deny decision."""


class DisabledRateLimiter:
    def check(self, tenant_id: str, cost: int = 1) -> RateDecision:
        return RateDecision(allowed=True, limit=0, remaining=0, reset_seconds=0)


class _Bucket:
    __slots__ = ("tokens", "last")

    def __init__(self, tokens: float, last: float):
        self.tokens = tokens
        self.last = last


class TokenBucketLimiter:
    """Refill rate = per_minute/60 tokens/s, capacity = per_minute + burst."""

    def __init__(
        self,
        per_minute: int = 120,
        burst: int = 40,
        clock=time.monotonic,
        *,
        idle_ttl_s: float | None = None,
        sweep_interval_s: float = 60.0,
    ):
        if per_minute <= 0:
            raise ValueError("per_minute must be positive")
        self.per_minute = per_minute
        self.capacity = per_minute + max(burst, 0)
        self.rate = per_minute / 60.0
        self._clock = clock
        # After capacity/rate idle seconds a bucket has fully refilled, so
        # discarding it loses no limiting state (a fresh bucket starts full).
        # Mirrors the Redis limiter's EXPIRE on its per-tenant hash.
        self.idle_ttl_s = (
            idle_ttl_s if idle_ttl_s is not None else (self.capacity / self.rate) + 1.0
        )
        self.sweep_interval_s = sweep_interval_s
        self._last_sweep = 0.0
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def check(self, tenant_id: str, cost: int = 1) -> RateDecision:
        if cost <= 0 or cost > self.capacity:
            raise ValueError("cost must be positive and no greater than bucket capacity")
        now = self._clock()
        with self._lock:
            self._maybe_sweep(now)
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

    def _maybe_sweep(self, now: float) -> None:
        """Reclaim long-idle tenant buckets at most once per interval.

        Callers hold ``self._lock``. The interval gate keeps the hot path
        amortized O(1); without it an O(tenants) scan would run per request.
        """
        if now - self._last_sweep < self.sweep_interval_s:
            return
        self._last_sweep = now
        expired = [
            tenant
            for tenant, bucket in self._buckets.items()
            if now - bucket.last >= self.idle_ttl_s
        ]
        for tenant in expired:
            del self._buckets[tenant]


class RedisTokenBucketLimiter:
    """Redis-backed token bucket shared by all ingestion replicas."""

    _SCRIPT = """
local now_parts = redis.call('TIME')
local now = tonumber(now_parts[1]) + tonumber(now_parts[2]) / 1000000
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local tokens = tonumber(redis.call('HGET', KEYS[1], 'tokens')) or capacity
local last = tonumber(redis.call('HGET', KEYS[1], 'last')) or now
local elapsed = math.max(now - last, 0)
tokens = math.min(capacity, tokens + elapsed * rate)
local allowed = 0
local retry = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
else
  retry = math.max(1, math.ceil((cost - tokens) / rate))
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'last', now)
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) + 1)
local remaining = math.floor(tokens)
local reset = math.max(1, math.ceil((capacity - remaining) / rate))
return {allowed, remaining, reset, retry}
"""

    def __init__(
        self,
        redis_url: str,
        per_minute: int = 120,
        burst: int = 40,
        *,
        client=None,
    ) -> None:
        if per_minute <= 0:
            raise ValueError("per_minute must be positive")
        self.per_minute = per_minute
        self.capacity = per_minute + max(burst, 0)
        self.rate = per_minute / 60.0
        if client is None:
            from redis import Redis

            client = Redis.from_url(
                redis_url,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
        self._client = client

    def check(self, tenant_id: str, cost: int = 1) -> RateDecision:
        if cost <= 0 or cost > self.capacity:
            raise ValueError("cost must be positive and no greater than bucket capacity")
        tenant_hash = hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()
        try:
            allowed, remaining, reset, retry = self._client.eval(
                self._SCRIPT,
                1,
                f"tracewarden:ingestion:rate:{tenant_hash}",
                self.capacity,
                self.rate,
                cost,
            )
        except Exception as exc:
            raise RateLimiterUnavailable("shared rate limiter is unavailable") from exc
        return RateDecision(
            allowed=bool(int(allowed)),
            limit=self.per_minute,
            remaining=max(int(remaining), 0),
            reset_seconds=max(int(reset), 1),
            retry_after=max(int(retry), 1) if not bool(int(allowed)) else None,
        )

    def ping(self) -> None:
        try:
            self._client.ping()
        except Exception as exc:
            raise RateLimiterUnavailable("shared rate limiter is unavailable") from exc

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()
