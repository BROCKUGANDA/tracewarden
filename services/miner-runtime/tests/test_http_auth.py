"""Dual-auth: bittensor http_auth path (fake module, no real bittensor needed)."""

from __future__ import annotations

import json
import sys
import types

import pytest
from fastapi.testclient import TestClient

import tracewarden_miner.http_auth as http_auth_mod
from conftest import make_challenge
from tracewarden_miner.analyzers import RuleBasedAnalyzer
from tracewarden_miner.auth import RequestAuthenticator
from tracewarden_miner.http_app import CHALLENGE_PATH, create_app
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.service import MinerService


class _Caller:
    def __init__(self, hotkey_ss58: str) -> None:
        self.hotkey_ss58 = hotkey_ss58


@pytest.fixture
def fake_bittensor(monkeypatch):
    fake = types.ModuleType("bittensor")
    ha = types.ModuleType("bittensor.http_auth")

    class _Store:
        pass

    def _verify(headers, body, *, method, path, self_hotkey_ss58, require_receiver, nonce_store, expected_crypto_type=None):
        if headers.get("x-bittensor-signature") == "good":
            return _Caller("5FakeValidatorHotkey")
        raise ValueError("bad signature")

    ha.InMemoryNonceStore = _Store
    ha.verify = _verify
    fake.http_auth = ha
    monkeypatch.setitem(sys.modules, "bittensor", fake)
    monkeypatch.setitem(sys.modules, "bittensor.http_auth", ha)
    monkeypatch.setattr(http_auth_mod, "_nonce_store", None)
    return http_auth_mod


def _client() -> TestClient:
    service = MinerService("miner-hk", RuleBasedAnalyzer(), limits=ResourceLimits(max_body_bytes=4000))
    auth = RequestAuthenticator({}, allow_empty=True)
    return TestClient(create_app(service, auth))


def _post(client: TestClient, payload: dict, signature: str):
    body = json.dumps(payload).encode()
    return client.post(
        CHALLENGE_PATH,
        content=body,
        headers={
            "content-type": "application/json",
            "x-bittensor-hotkey": "5FakeValidatorHotkey",
            "x-bittensor-signature": signature,
        },
    )


def test_http_auth_accepted(fake_bittensor, monkeypatch, benign_events):
    monkeypatch.setenv("TW_MINER_HOTKEY_SS58", "5MinerHotkey")
    r = _post(_client(), make_challenge(benign_events), "good")
    assert r.status_code == 200, r.text


def test_http_auth_rejected_signature(fake_bittensor, monkeypatch, benign_events):
    monkeypatch.setenv("TW_MINER_HOTKEY_SS58", "5MinerHotkey")
    r = _post(_client(), make_challenge(benign_events), "bad")
    assert r.status_code == 401


def test_http_auth_allowlist(fake_bittensor, monkeypatch, benign_events):
    monkeypatch.setenv("TW_MINER_HOTKEY_SS58", "5MinerHotkey")
    monkeypatch.setenv("TW_MINER_ALLOWED_VALIDATORS", "5SomeoneElse")
    r = _post(_client(), make_challenge(benign_events), "good")
    assert r.status_code == 401


def test_build_app_from_env_derives_receiver_ss58(monkeypatch):
    """Receiver identity must come from TW_MINER_HOTKEY when SS58 is unset.

    Regression: validator-signed challenges 401'd against public miners
    because verify_http_auth ran with an empty receiver.
    """
    import os

    from tracewarden_miner.__main__ import build_app_from_env

    monkeypatch.setenv("TW_MINER_HOTKEY", "5MinerHotkeyDerived")
    monkeypatch.setenv("TW_MINER_PUBLIC", "1")
    monkeypatch.delenv("TW_MINER_HOTKEY_SS58", raising=False)
    monkeypatch.delenv("TW_VALIDATOR_SECRETS", raising=False)
    build_app_from_env()
    assert os.environ["TW_MINER_HOTKEY_SS58"] == "5MinerHotkeyDerived"

    monkeypatch.setenv("TW_MINER_HOTKEY_SS58", "5ExplicitReceiver")
    build_app_from_env()
    assert os.environ["TW_MINER_HOTKEY_SS58"] == "5ExplicitReceiver"
