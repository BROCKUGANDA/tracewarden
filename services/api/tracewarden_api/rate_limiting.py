"""Atomic request counters for local development and multi-replica deployments."""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Protocol

_WINDOW_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('PTTL', KEYS[1])
return {count, ttl}
"""
_REDIS_KEY_PREFIX = "tracewarden:rate-limit:v1"
_LOCAL_MAX_BUCKETS = 10_000


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class RateLimiter(Protocol):
    def consume(
        self, bucket: str, *, limit: int, window_seconds: int = 60
    ) -> RateLimitDecision: ...

    def ping(self) -> None: ...

    def close(self) -> None: ...


def _decision(count: int, ttl_ms: int, limit: int, window_seconds: int) -> RateLimitDecision:
    retry_after = math.ceil(ttl_ms / 1000) if ttl_ms > 0 else window_seconds
    return RateLimitDecision(
        allowed=count <= limit,
        limit=limit,
        remaining=max(limit - count, 0),
        retry_after=max(retry_after, 1),
    )


class InMemoryRateLimiter:
    """Thread-safe local adapter. State is bounded and intentionally not shared."""

    def __init__(self, *, clock=time.monotonic, max_buckets: int = _LOCAL_MAX_BUCKETS) -> None:
        self._clock = clock
        self._max_buckets = max_buckets
        self._lock = threading.Lock()
        self._windows: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def consume(
        self, bucket: str, *, limit: int, window_seconds: int = 60
    ) -> RateLimitDecision:
        if limit <= 0:
            return RateLimitDecision(True, limit, 0, 1)
        now = self._clock()
        with self._lock:
            window_start, count = self._windows.get(bucket, (now, 0))
            if now - window_start >= window_seconds:
                window_start, count = now, 0
            count += 1
            self._windows[bucket] = (window_start, count)
            self._windows.move_to_end(bucket)

            if len(self._windows) > self._max_buckets:
                cutoff = now - window_seconds
                expired = [
                    key
                    for key, (started, _count) in self._windows.items()
                    if started <= cutoff
                ]
                for key in expired:
                    self._windows.pop(key, None)
                while len(self._windows) > self._max_buckets:
                    self._windows.popitem(last=False)

            ttl_ms = int(max(window_seconds - (now - window_start), 0) * 1000)
        return _decision(count, ttl_ms, limit, window_seconds)

    def ping(self) -> None:
        return None

    def close(self) -> None:
        return None


class RedisRateLimiter:
    """Shared fixed-window counters using one atomic Redis Lua operation."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def consume(
        self, bucket: str, *, limit: int, window_seconds: int = 60
    ) -> RateLimitDecision:
        if limit <= 0:
            return RateLimitDecision(True, limit, 0, 1)
        digest = hashlib.sha256(bucket.encode("utf-8")).hexdigest()
        key = f"{_REDIS_KEY_PREFIX}:{digest}"
        result = self._client.eval(
            _WINDOW_SCRIPT,
            1,
            key,
            max(window_seconds, 1) * 1000,
        )
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            raise RuntimeError("Redis rate limiter returned an invalid counter result")
        count, ttl_ms = int(result[0]), int(result[1])
        return _decision(count, ttl_ms, limit, window_seconds)

    def ping(self) -> None:
        if not self._client.ping():
            raise RuntimeError("Redis rate-limit service did not answer PING")

    def close(self) -> None:
        self._client.close()


def create_rate_limiter(
    *,
    backend: str,
    redis_url: str,
    connect_timeout_seconds: float = 1.0,
    socket_timeout_seconds: float = 1.0,
) -> RateLimiter:
    if backend == "memory":
        return InMemoryRateLimiter()
    if backend != "redis":
        raise ValueError(f"Unsupported rate-limit backend: {backend}")
    if not redis_url:
        raise ValueError("TRACEWARDEN_REDIS_URL is required for the Redis rate-limit backend")
    try:
        import redis
    except ImportError as exc:  # pragma: no cover - dependency wiring is checked in CI/build
        raise RuntimeError(
            "Install the API Redis extra to use TRACEWARDEN_RATE_LIMIT_BACKEND=redis"
        ) from exc
    client = redis.Redis.from_url(
        redis_url,
        decode_responses=True,
        protocol=2,
        socket_connect_timeout=connect_timeout_seconds,
        socket_timeout=socket_timeout_seconds,
        max_connections=128,
        client_name="tracewarden-api-rate-limiter",
    )
    return RedisRateLimiter(client)
