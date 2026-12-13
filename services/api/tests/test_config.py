"""Production configuration is fail-closed."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tracewarden_api.config import Settings

_BASE = {
    "_env_file": None,
    "environment": "production",
    "public_app_url": "https://tracewarden.test",
    "rate_limit_backend": "redis",
    "redis_url": "redis://:secret@redis:6379/0",
    "webhook_secret_encryption_key": "x" * 32,
    "webhook_signing_secret": "managed-test-signing-secret",
    "payment_provider": "paystack",
}


def test_production_refuses_the_testnet_gamma_network_default() -> None:
    with pytest.raises(ValidationError, match="GAMMA_NETWORK"):
        Settings(**_BASE)


def test_production_requires_an_explicit_gamma_netuid() -> None:
    with pytest.raises(ValidationError, match="GAMMA_NETUID"):
        Settings(**_BASE, gamma_network="finney")


def test_production_accepts_explicit_mainnet_gamma() -> None:
    settings = Settings(**_BASE, gamma_network="finney", gamma_netuid=311)
    assert settings.gamma_network == "finney"
    assert settings.gamma_netuid == 311
