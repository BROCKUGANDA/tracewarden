"""Encrypted webhook secret persistence and production configuration rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tracewarden_api.commercial.webhook_secrets import WebhookSecretCipher
from tracewarden_api.config import Settings


def test_webhook_secret_cipher_round_trip_is_bound_to_tenant_and_endpoint() -> None:
    cipher = WebhookSecretCipher("a-long-test-key-for-webhook-encryption-32-bytes")
    token = cipher.encrypt("whsec_secret-value", tenant_id="tenant-a", endpoint_id="endpoint-1")

    assert "whsec_secret-value" not in token
    assert cipher.decrypt(token, tenant_id="tenant-a", endpoint_id="endpoint-1") == (
        "whsec_secret-value"
    )
    with pytest.raises(ValueError, match="could not be authenticated"):
        cipher.decrypt(token, tenant_id="tenant-b", endpoint_id="endpoint-1")


def test_webhook_secret_cipher_rejects_short_master_key() -> None:
    with pytest.raises(ValueError, match="at least 32 bytes"):
        WebhookSecretCipher("too-short")


def test_production_settings_require_a_managed_webhook_encryption_key() -> None:
    with pytest.raises(ValidationError, match="must be set in production"):
        Settings(
            _env_file=None,
            environment="production",
            public_app_url="https://tracewarden.test",
            gamma_network="finney",
            gamma_netuid=1,
        )

    configured = Settings(
        _env_file=None,
        environment="production",
        public_app_url="https://tracewarden.test",
        gamma_network="finney",
        gamma_netuid=1,
        rate_limit_backend="redis",
        redis_url="redis://:managed-test-password@127.0.0.1:6379/0",
        webhook_secret_encryption_key="managed-production-key-with-more-than-32-bytes",
        webhook_signing_secret="managed-test-signing-secret",
        payment_provider="paystack",
    )
    assert configured.webhook_secret_encryption_key.startswith("managed-")


def test_production_settings_require_a_real_webhook_signing_secret() -> None:
    with pytest.raises(ValidationError, match="WEBHOOK_SIGNING_SECRET must be set in production"):
        Settings(
            _env_file=None,
            environment="production",
            public_app_url="https://tracewarden.test",
            gamma_network="finney",
            gamma_netuid=1,
            rate_limit_backend="redis",
            redis_url="redis://:managed-test-password@127.0.0.1:6379/0",
            webhook_secret_encryption_key="managed-production-key-with-more-than-32-bytes",
        )
