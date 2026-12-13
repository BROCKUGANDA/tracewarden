"""TAO contracts endpoints: registry, balances (fake reader), tx builder (offline)."""

from __future__ import annotations

import pytest

from tracewarden_api.routers import tao as tao_router
from tracewarden_api.services.tao import encode_call, keccak256

ADDR = "0x000000000000000000000000000000000000dEaD"
HOTKEY = "0x" + "ab" * 32


def _auth(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


class FakeReader:
    def balances(self, address, chain_id, netuid, hotkey_hex=None):
        return {
            "address": address,
            "chain_id": chain_id,
            "native_wei": "500000000000000000",
            "native_tao": "0.5",
            "wrapped_tao_wei": "10000000000000000",
            "samu_wei": None,
            "mirror_coldkey_hex": "0x" + "cd" * 32,
            "stake_alpha_units": "865412012402" if hotkey_hex else None,
            "stake_netuid": netuid if hotkey_hex else None,
        }

    def estimate_gas(self, chain_id, tx):
        return 100000


@pytest.fixture(autouse=True)
def _fake_reader(app):
    app.dependency_overrides[tao_router.get_tao_reader] = lambda: FakeReader()
    yield
    app.dependency_overrides.clear()


def test_keccak_vectors():
    assert keccak256(b"").hex() == (
        "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    )
    assert encode_call("deposit", [], []).startswith("0xd0e30db0")
    assert encode_call("withdraw", ["uint256"], [5]).startswith("0x2e1a7d4d")


def test_contracts_registry(client, tenants):
    r = client.get("/api/v1/tao/contracts", headers=_auth(tenants["alpha"].api_key))
    assert r.status_code == 200
    body = r.json()
    assert body["chain_id"] == 945
    by_key = {c["key"]: c for c in body["contracts"]}
    assert by_key["wrappedTao"]["verified"] is True
    assert by_key["wrappedTao"]["address"].startswith("0xcBeB")
    assert by_key["samu"]["verified"] is True
    assert len(by_key["samu"]["address"]) == 42


def test_contracts_mainnet_empty(client, tenants):
    r = client.get(
        "/api/v1/tao/contracts", params={"chain_id": 964}, headers=_auth(tenants["alpha"].api_key)
    )
    assert r.status_code == 200
    assert r.json()["contracts"] == []


def test_balances_fake_reader(client, tenants):
    r = client.get(
        "/api/v1/tao/balances",
        params={"address": ADDR, "hotkey_hex": HOTKEY},
        headers=_auth(tenants["alpha"].api_key),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["native_tao"] == "0.5"
    assert body["stake_alpha_units"] == "865412012402"


def test_balances_requires_auth(client):
    r = client.get("/api/v1/tao/balances", params={"address": ADDR})
    assert r.status_code == 401


def _build(client, key, payload):
    return client.post("/api/v1/tao/tx-builder", json=payload, headers=_auth(key))


def test_builder_wrap(client, tenants):
    r = _build(client, tenants["alpha"].api_key, {"action": "wrap", "params": {"amount_tao": "0.01"}})
    assert r.status_code == 200, r.text
    txs = r.json()["transactions"]
    assert len(txs) == 1
    assert txs[0]["value_wei"] == "10000000000000000"
    assert txs[0]["data"] == "0xd0e30db0"
    assert txs[0]["to"].startswith("0xcBeB")


def test_builder_stake_and_unstake_denominations(client, tenants):
    key = tenants["alpha"].api_key
    r = _build(
        client, key,
        {"action": "stake", "params": {"hotkey_hex": HOTKEY, "netuid": 693, "amount_tao": "0.01"}},
    )
    assert r.status_code == 200, r.text
    tx = r.json()["transactions"][0]
    assert tx["to"] == "0x0000000000000000000000000000000000000805"
    assert tx["value_wei"] == "10000000000000000"
    # words: hotkey(32B) | amount rao 1e7 | netuid 693
    tail = tx["data"][-128:]
    assert tail[:64] == f"{10**7:064x}"
    assert tail[64:] == f"{693:064x}"

    r = _build(
        client, key,
        {"action": "unstake", "params": {"hotkey_hex": HOTKEY, "netuid": 693, "amount_alpha": "865"}},
    )
    assert r.status_code == 200, r.text
    tx = r.json()["transactions"][0]
    assert tx["value_wei"] == "0"
    tail = tx["data"][-128:]
    assert tail[:64] == f"{865 * 10**9:064x}"


def test_builder_viewer_role_forbidden(client, tenants):
    r = _build(
        client, tenants["viewer"].api_key,
        {"action": "wrap", "params": {"amount_tao": "0.01"}},
    )
    assert r.status_code == 403


def test_builder_unknown_action_and_mainnet_wrap(client, tenants):
    key = tenants["alpha"].api_key
    r = _build(client, key, {"action": "nope", "params": {}})
    assert r.status_code == 400
    r = _build(
        client, key,
        {"action": "wrap", "chain_id": 964, "params": {"amount_tao": "0.01"}},
    )
    assert r.status_code == 400


def test_builder_swap_requires_from(client, tenants):
    r = _build(
        client, tenants["alpha"].api_key,
        {"action": "swap", "params": {"token_in": "SAMU", "amount": "1000"}},
    )
    assert r.status_code == 400
