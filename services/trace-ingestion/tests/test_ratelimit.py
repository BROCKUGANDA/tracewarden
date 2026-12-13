from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

from tracewarden_ingestion.api.app import create_app
from tracewarden_ingestion.config import Settings
from tracewarden_ingestion.ratelimit import (
    RateLimiterUnavailable,
    RedisTokenBucketLimiter,
    TokenBucketLimiter,
)


class ScriptedRedis:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def eval(self, script, key_count, key, capacity, rate, cost):
        self.calls.append((script, key_count, key, capacity, rate, cost))
        return self.replies.pop(0)

    def ping(self):
        return True

    def close(self):
        return None


def test_redis_token_bucket_maps_atomic_shared_decisions_and_hashes_tenant():
    redis = ScriptedRedis([[1, 9, 10, 0], [0, 0, 60, 3], [1, 9, 10, 0]])
    limiter = RedisTokenBucketLimiter(
        "redis://redis:6379/1", per_minute=60, burst=10, client=redis
    )

    first = limiter.check("tenant-a")
    denied = limiter.check("tenant-a")
    other_tenant = limiter.check("tenant-b")

    assert first.allowed is True
    assert first.remaining == 9
    assert denied.allowed is False
    assert denied.retry_after == 3
    assert denied.headers()["Retry-After"] == "3"
    assert other_tenant.allowed is True
    assert redis.calls[0][1] == 1
    assert redis.calls[0][0].count("HSET") == 1
    assert redis.calls[0][2] == redis.calls[1][2]
    assert redis.calls[0][2] == f"tracewarden:ingestion:rate:{hashlib.sha256(b'tenant-a').hexdigest()}"
    assert redis.calls[2][2] != redis.calls[0][2]


def test_redis_limiter_failure_does_not_allow_request():
    class BrokenRedis:
        def eval(self, *_args):
            raise OSError("redis down")

    limiter = RedisTokenBucketLimiter("redis://redis:6379/1", client=BrokenRedis())
    with pytest.raises(RateLimiterUnavailable):
        limiter.check("tenant-a")


def test_local_bucket_rejects_invalid_cost():
    limiter = TokenBucketLimiter(per_minute=60, burst=10)
    with pytest.raises(ValueError, match="cost"):
        limiter.check("tenant-a", cost=0)
    with pytest.raises(ValueError, match="cost"):
        limiter.check("tenant-a", cost=71)


def test_rate_backend_outage_fails_closed_for_sync_and_async_routes():
    class BrokenLimiter:
        def check(self, *_args):
            raise RateLimiterUnavailable("redis down")

    app = create_app(Settings(storage_backend="memory"), limiter=BrokenLimiter())
    with TestClient(app) as client:
        sync_response = client.post("/api/v1/traces", json={})
        async_response = client.put(
            "/api/v1/uploads/upl_unknown", content=b"chunk"
        )

    assert sync_response.status_code == 503
    assert sync_response.json()["code"] == "rate-limiter-unavailable"
    assert sync_response.headers["Retry-After"] == "1"
    assert async_response.status_code == 503
    assert async_response.json()["code"] == "rate-limiter-unavailable"