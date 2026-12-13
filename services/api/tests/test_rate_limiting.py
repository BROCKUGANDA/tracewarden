"""Shared Redis rate-limit adapter contracts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tracewarden_api.config import Settings
from tracewarden_api.rate_limiting import RedisRateLimiter


class SharedRedisDouble:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def eval(self, script: str, key_count: int, key: str, ttl_ms: int) -> list[int]:
        assert "INCR" in script
        assert key_count == 1
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        return [count, ttl_ms]

    def ping(self) -> bool:
        return True

    def close(self) -> None:
        pass


def test_redis_adapters_share_atomic_counter_without_disclosing_bucket() -> None:
    client = SharedRedisDouble()
    first_replica = RedisRateLimiter(client)
    second_replica = RedisRateLimiter(client)

    first = first_replica.consume("tenant:organization-secret", limit=2)
    second = second_replica.consume("tenant:organization-secret", limit=2)
    third = first_replica.consume("tenant:organization-secret", limit=2)

    assert first.allowed and second.allowed
    assert not third.allowed
    assert third.remaining == 0
    assert len(client.counts) == 1
    stored_key = next(iter(client.counts))
    assert stored_key.startswith("tracewarden:rate-limit:v1:")
    assert "organization-secret" not in stored_key


def test_redis_adapter_keeps_tenants_in_separate_buckets() -> None:
    client = SharedRedisDouble()
    limiter = RedisRateLimiter(client)

    assert limiter.consume("tenant:alpha", limit=1).allowed
    assert limiter.consume("tenant:beta", limit=1).allowed
    assert len(client.counts) == 2


def test_production_requires_authenticated_shared_redis_backend() -> None:
    with pytest.raises(ValidationError, match="RATE_LIMIT_BACKEND=redis"):
        Settings(
            _env_file=None,
            environment="production",
            public_app_url="https://tracewarden.test",
            gamma_network="finney",
            gamma_netuid=1,
            webhook_secret_encryption_key="x" * 32,
        )

    with pytest.raises(ValidationError, match="Redis authentication"):
        Settings(
            _env_file=None,
            environment="production",
            public_app_url="https://tracewarden.test",
            gamma_network="finney",
            gamma_netuid=1,
            rate_limit_backend="redis",
            redis_url="redis://redis:6379/0",
            webhook_secret_encryption_key="x" * 32,
        )

    settings = Settings(
        _env_file=None,
        environment="production",
        public_app_url="https://tracewarden.test",
        gamma_network="finney",
        gamma_netuid=1,
        rate_limit_backend="redis",
        redis_url="redis://:secret@redis:6379/0",
        webhook_secret_encryption_key="x" * 32,
        webhook_signing_secret="managed-test-signing-secret",
        payment_provider="paystack",
    )
    assert settings.rate_limit_backend == "redis"
