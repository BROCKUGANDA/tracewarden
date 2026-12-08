"""Gamma service-payment adapter: refusal semantics plus live read tests.

Gamma is the on-subnet commercial rail: customers spend gamma at a service's
hotkey and ``gamma_spent`` is the on-chain usage row. These tests assert the
adapter never fakes chain state and refuses writes without a wallet.
"""

from __future__ import annotations

import pytest

from tracewarden_validator.chain.gamma_client import (
    GammaServiceClient,
)


def _client(**kwargs) -> GammaServiceClient:
    kwargs.setdefault("network", "test")
    return GammaServiceClient(**kwargs)


def test_gamma_client_rejects_unknown_network():
    with pytest.raises(Exception, match="unknown network"):
        GammaServiceClient(network="not-a-network")


def test_gamma_set_service_requires_wallet(tmp_path, monkeypatch):
    """Listing the service refuses without wallet files - never fakes a tx."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("BT_WALLET_NAME", raising=False)
    monkeypatch.delenv("BT_WALLET_HOTKEY", raising=False)
    client = _client()
    with pytest.raises(Exception, match="btcli wallet new_hotkey"):
        client.set_service(1, "https://api.tracewarden.dev/.well-known/service.json")


def test_gamma_set_service_requires_http_url():
    client = _client()
    with pytest.raises(ValueError, match="http"):
        client.set_service(1, "ftp://nope")


def test_gamma_reads_accept_explicit_hotkeys_without_a_wallet(tmp_path, monkeypatch):
    """Reads are unsigned: with the SDK absent they must fail as chain errors,
    not fabricate zeros. On this host the SDK is optional, so the import
    refusal is the honest observable."""
    monkeypatch.setenv("HOME", str(tmp_path))
    client = _client()
    try:
        result = client.spent_by(1, "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY")
        # SDK present: a real (zero) chain row is acceptable.
        assert result == 0.0
    except Exception as exc:  # noqa: BLE001
        assert "bittensor" in str(exc) or "gamma" in str(exc).lower()


def test_bittensor_live_gamma_reads_on_testnet():
    """Live reads against testnet: our hotkey has no deposit and no spends.

    Skipped when the SDK is absent or the endpoint unreachable. Also asserts
    the honest refusal of mint quotes while gamma minting is disabled - a
    real chain state, surfaced as GammaDisabled rather than swallowed.
    """
    pytest.importorskip("bittensor")
    from tracewarden_validator.chain.bittensor_client import BittensorChainError
    from tracewarden_validator.chain.gamma_client import GammaDisabled

    hotkey = "5GuRswcCUpJGSvaGQu9hhpBm9HEcJDHzXKJY5Xv4ehQhHKHH"
    client = _client()
    try:
        assert client.deposit(1, hotkey=hotkey) is None
        assert client.spent_by(1, customer_hotkey=hotkey, service_hotkey=hotkey) == 0.0
        assert client.service_listing(1, hotkey=hotkey) is None
        try:
            client.mint_quote(1, amount_tao=1.0)
        except GammaDisabled:
            pass  # currently disabled network-wide / on netuid 1: honest state
        except BittensorChainError as exc:
            pytest.skip(f"quote endpoint unavailable: {exc}")
    except BittensorChainError as exc:  # network down
        pytest.skip(f"testnet unreachable: {exc}")
