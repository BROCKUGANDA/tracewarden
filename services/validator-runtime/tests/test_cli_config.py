"""The CLI's chain-target wiring: env-driven netuid and per-netuid registration."""

from __future__ import annotations

import json

from tracewarden_validator.__main__ import _env_int, load_miners, load_secrets


def test_env_int_reads_the_netuid(monkeypatch):
    monkeypatch.setenv("TRACEWARDEN_NETUID", "42")
    assert _env_int("TRACEWARDEN_NETUID", 1) == 42
    monkeypatch.setenv("TRACEWARDEN_NETUID", "")
    assert _env_int("TRACEWARDEN_NETUID", 1) == 1
    monkeypatch.delenv("TRACEWARDEN_NETUID")
    assert _env_int("TRACEWARDEN_NETUID", 1) == 1


def _miners_file(tmp_path):
    path = tmp_path / "miners.json"
    path.write_text(
        json.dumps([{"hotkey": "hk-1", "base_url": "http://127.0.0.1:9100", "secret_hex": "00" * 32}]),
        encoding="utf-8",
    )
    return path


def test_load_miners_registers_on_the_requested_netuid(tmp_path):
    path = _miners_file(tmp_path)
    chain, secrets = load_miners(path, 42)
    assert [m.hotkey for m in chain.metagraph(42).miners] == ["hk-1"]
    assert chain.metagraph(1).miners == ()
    assert secrets["hk-1"] == bytes(32)


def test_load_secrets_never_touches_the_chain(tmp_path):
    assert load_secrets(_miners_file(tmp_path)) == {"hk-1": bytes(32)}
