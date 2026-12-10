"""Gamma balance endpoint contract (fake reader; no SDK, no network)."""

from __future__ import annotations

import pytest

from tracewarden_api.problems import ProblemError
from tracewarden_api.routers import gamma as gamma_router
from tracewarden_api.services.gamma import SdkGammaReader


class FakeReader:
    def deposit(self, netuid, hotkey_ss58):
        if hotkey_ss58 == "hk-funded":
            return {
                "netuid": netuid,
                "hotkey": hotkey_ss58,
                "balance_gamma": "1.465842508",
                "spendable_gamma": "1.465842508",
                "daily_spend_cap_gamma": None,
            }
        return None

    def spent_at_service(self, netuid, hotkey_ss58, service_hotkey_ss58):
        return "0.25"


@pytest.fixture(autouse=True)
def _fake_reader(app, monkeypatch):
    reader = FakeReader()
    app.dependency_overrides[gamma_router.get_gamma_reader] = lambda: reader
    yield
    app.dependency_overrides.clear()


def test_balance_with_deposit(client):
    r = client.get("/api/v1/gamma/balance", params={"hotkey": "hk-funded"})
    assert r.status_code == 200
    body = r.json()
    assert body["balance_gamma"] == "1.465842508"
    assert body["netuid"] == 693
    assert body["spent_at_service_gamma"] == "0.25"
    assert body["deposit"]["hotkey"] == "hk-funded"


def test_balance_without_deposit_is_zero(client):
    r = client.get("/api/v1/gamma/balance", params={"hotkey": "hk-empty"})
    assert r.status_code == 200
    body = r.json()
    assert body["deposit"] is None
    assert body["balance_gamma"] == "0"
    assert body["spendable_gamma"] == "0"


def test_sdk_reader_without_sdk_is_503(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "bittensor":
            raise ImportError("blocked for test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    reader = SdkGammaReader(network="test")
    with pytest.raises(ProblemError) as exc:
        reader.deposit(693, "hk-funded")
    assert exc.value.status == 503
    assert exc.value.code == "gamma-unavailable"
