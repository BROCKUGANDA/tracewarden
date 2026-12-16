"""ServeAxon publication: dry-run plans only; apply executes once."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from tracewarden_miner.serve_axon import ServeAxonError, serve_axon


class _FakeSubtensor:
    def __init__(self, *, plan_ok: bool = True) -> None:
        self.plan_ok = plan_ok
        self.plan_calls = 0
        self.execute_calls = 0

    def plan(self, intent, wallet):  # noqa: ANN001 — fake SDK surface
        self.plan_calls += 1
        if self.plan_ok:
            return SimpleNamespace(ok=True)
        return SimpleNamespace(ok=False, error=SimpleNamespace(code="insufficient_funds", remediation="fund the coldkey"))  # fmt: skip

    def execute(self, intent, wallet):  # noqa: ANN001 — fake SDK surface
        self.execute_calls += 1
        return SimpleNamespace(success=True, extrinsic_hash="0xabc123")


def _fake_bittensor(calls: list) -> SimpleNamespace:
    def build(name, params):  # noqa: ANN001 — fake SDK surface
        calls.append((name, params))
        return SimpleNamespace(name=name, params=params)

    return SimpleNamespace(
        intents=SimpleNamespace(build=build),
        Policy=lambda **kw: SimpleNamespace(**kw),  # noqa: ARG005
        Subtensor=lambda **kw: None,  # noqa: ARG005
    )


def _serve(subtensor, calls, **overrides):
    kwargs = dict(
        network="devnet",
        netuid=3,
        ip="203.0.113.10",
        port=9100,
        _bittensor=_fake_bittensor(calls),
        _subtensor=subtensor,
        _wallet_obj=object(),
    )
    kwargs.update(overrides)
    return serve_axon(**kwargs)


def test_dry_run_plans_without_executing():
    calls: list = []
    subtensor = _FakeSubtensor()
    result = _serve(subtensor, calls)
    assert result.applied is False
    assert result.tx_hash is None
    assert subtensor.plan_calls == 1
    assert subtensor.execute_calls == 0
    assert calls == [
        ("serve_axon", {"netuid": 3, "ip": "203.0.113.10", "port": 9100, "protocol": 1})
    ]


def test_apply_executes_and_returns_tx():
    calls: list = []
    subtensor = _FakeSubtensor()
    result = _serve(subtensor, calls, apply=True)
    assert result.applied is True
    assert result.tx_hash == "0xabc123"
    assert subtensor.execute_calls == 1


def test_plan_rejection_surfaces_and_skips_execute():
    calls: list = []
    subtensor = _FakeSubtensor(plan_ok=False)
    with pytest.raises(ServeAxonError, match="insufficient_funds"):
        _serve(subtensor, calls, apply=True)
    assert subtensor.execute_calls == 0
