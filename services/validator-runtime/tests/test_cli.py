"""The operator CLI: local round end to end, and the real-chain wiring.

The real-chain paths run ``main()`` against a ``BittensorChainClient`` whose
chain reads are monkeypatched to a deterministic metagraph: no SDK and no
network are involved, so these tests run everywhere and still exercise the
exact wiring the CLI uses on a real subnet.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
import pytest
from conftest import T0, FakeFleet, honest_miner

from tracewarden_validator.__main__ import main
from tracewarden_validator.chain import (
    MetagraphSnapshot,
    MinerEndpoint,
    RegistrationInfo,
    WeightSubmission,
)
from tracewarden_validator.chain.bittensor_client import BittensorChainClient
from tracewarden_validator.chain.local import LocalChainClient

HONEST = "miner-honest"
SECRET = b"secret-honest-secret-honest-0001"


def _case_file(tmp_path, malicious_case):
    row = {
        "case_id": malicious_case.case_id,
        "benchmark_version": "1.0.0",
        "trace": malicious_case.trace.model_dump(mode="json"),
        "ground_truth": {
            "malicious": True,
            "categories": ["privilege_boundary_violation"],
            "required_actions": ["block"],
        },
    }
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return path


def _miners_file(tmp_path, hotkeys=((HONEST, SECRET),)):
    path = tmp_path / "miners.json"
    path.write_text(
        json.dumps(
            [
                {"hotkey": hk, "base_url": f"http://{hk}.local", "secret_hex": secret.hex()}
                for hk, secret in hotkeys
            ]
        ),
        encoding="utf-8",
    )
    return path


def _fleet(monkeypatch) -> FakeFleet:
    fleet = FakeFleet({HONEST: SECRET}, routes={"honest.local": HONEST})
    fleet.set(HONEST, honest_miner(("privilege_boundary_violation",)))
    monkeypatch.setattr(
        "tracewarden_validator.dispatch.ChallengeDispatcher._client",
        lambda self: httpx.AsyncClient(timeout=self.timeout_s, transport=fleet.transport()),
    )
    return fleet


def _fake_chain(monkeypatch, miners) -> BittensorChainClient:
    chain = BittensorChainClient(network="test")
    snapshot = MetagraphSnapshot(
        netuid=1,
        block=500,
        captured_at=datetime.now(UTC),
        miners=tuple(miners),
        validator_hotkeys=("validator-a",),
    )
    monkeypatch.setattr(chain, "metagraph", lambda netuid: snapshot)
    monkeypatch.setattr(chain, "own_hotkey_ss58", lambda: "validator-local")
    monkeypatch.setattr(chain, "challenge_rotation", LocalChainClient().challenge_rotation)
    monkeypatch.setattr(chain, "last_weight_submission", lambda netuid: None)
    submitted: dict[str, dict[str, int]] = {}

    def _submit(netuid, weights):
        from tracewarden_validator.chain.client import WeightSubmission

        submitted["weights"] = weights
        return WeightSubmission(
            netuid=netuid, weights=dict(weights), submitted_at=T0, block=501, tx_hash="tx-fake"
        )

    monkeypatch.setattr(chain, "submit_weights", _submit)
    monkeypatch.setattr(
        "tracewarden_validator.__main__.BittensorChainClient", lambda **kwargs: chain
    )
    return chain


def test_local_round_runs_end_to_end(monkeypatch, tmp_path, malicious_case):
    fleet = _fleet(monkeypatch)
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
        ]
    )
    assert code == 0
    assert {hk for hk, _ in fleet.calls} == {HONEST}
    evaluations = (tmp_path / "records" / "evaluations.jsonl").read_text(encoding="utf-8")
    assert json.loads(evaluations.splitlines()[0])["miner_hotkey"] == HONEST


def test_network_mode_warns_about_miners_without_secrets(
    monkeypatch, tmp_path, malicious_case, capsys
):
    _fleet(monkeypatch)
    _fake_chain(
        monkeypatch,
        [
            MinerEndpoint(hotkey=HONEST, uid=0, base_url="http://honest.local"),
            MinerEndpoint(hotkey="miner-unknown", uid=1, base_url="http://unknown.local"),
        ],
    )
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
            "--netuid",
            "1",
            "--network",
            "test",
        ]
    )
    assert code == 0
    err = capsys.readouterr().err
    assert "1 metagraph miner(s) have no secret" in err
    assert "miner-unknown" in err
    assert HONEST not in err.split(":", 1)[1]


def test_network_mode_round_scores_and_submits(monkeypatch, tmp_path, malicious_case, capsys):
    _fleet(monkeypatch)
    monkeypatch.setattr("builtins.input", lambda _prompt: "SUBMIT WEIGHTS test 1")
    chain = _fake_chain(
        monkeypatch, [MinerEndpoint(hotkey=HONEST, uid=0, base_url="http://honest.local")]
    )
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
            "--netuid",
            "1",
            "--network",
            "test",
            "--submit",
        ]
    )
    assert code == 0
    out = capsys.readouterr()
    assert "chain=test netuid=1" in out.out
    assert "warning" not in out.err
    submissions = (tmp_path / "records" / "weight_submissions.jsonl").read_text(encoding="utf-8")
    assert json.loads(submissions.splitlines()[0])["weights"] == {HONEST: 65535}
    assert chain.last_weight_submission(1) is None  # monkeypatched read, not the fake write


def test_network_mode_does_not_submit_weights_without_explicit_opt_in(
    monkeypatch, tmp_path, malicious_case
):
    _fleet(monkeypatch)
    _fake_chain(
        monkeypatch, [MinerEndpoint(hotkey=HONEST, uid=0, base_url="http://honest.local")]
    )
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
            "--netuid",
            "1",
            "--network",
            "test",
        ]
    )
    assert code == 0
    assert not (tmp_path / "records" / "weight_submissions.jsonl").exists()


def test_network_mode_rejects_mismatched_submission_confirmation(
    monkeypatch, tmp_path, malicious_case
):
    _fleet(monkeypatch)
    _fake_chain(
        monkeypatch, [MinerEndpoint(hotkey=HONEST, uid=0, base_url="http://honest.local")]
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "SUBMIT WEIGHTS mainnet 1")
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
            "--netuid",
            "1",
            "--network",
            "test",
            "--submit",
        ]
    )
    assert code == 2
    assert not (tmp_path / "records" / "weight_submissions.jsonl").exists()


def test_status_mode_reports_chain_state_without_benchmark_or_writes(monkeypatch, capsys):
    snapshot = MetagraphSnapshot(
        netuid=42,
        block=12345,
        captured_at=T0,
        miners=(MinerEndpoint(hotkey=HONEST, uid=0, base_url="http://honest.local"),),
        validator_hotkeys=("validator-a",),
    )
    chain = BittensorChainClient(network="mainnet")
    monkeypatch.setattr(chain, "metagraph", lambda netuid: snapshot)
    monkeypatch.setattr(chain, "own_hotkey_ss58", lambda: "validator-a")
    monkeypatch.setattr(
        chain,
        "registration",
        lambda hotkey, netuid: RegistrationInfo(hotkey, True, uid=1, stake=2.5),
    )
    monkeypatch.setattr(
        chain,
        "last_weight_submission",
        lambda netuid: WeightSubmission(
            netuid=netuid, weights={HONEST: 65535}, submitted_at=T0, block=12340
        ),
    )
    monkeypatch.setattr(
        chain,
        "submit_weights",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("status must be read-only")),
    )
    monkeypatch.setattr(
        "tracewarden_validator.__main__.BittensorChainClient", lambda **kwargs: chain
    )

    code = main(["--status", "--network", "mainnet", "--netuid", "42"])

    assert code == 0
    status = json.loads(capsys.readouterr().out)
    assert status["status"] == "ok"
    assert status["network"] == "mainnet"
    assert status["netuid"] == 42
    assert status["block"] == 12345
    assert status["registration"]["registered"] is True
    assert status["weights"]["state"] == "visible"
    assert status["emissions"]["state"] == "not_supported_by_current_adapter"


def test_network_mode_without_reachable_miners_exits_nonzero(
    monkeypatch, tmp_path, malicious_case, capsys
):
    _fleet(monkeypatch)
    _fake_chain(
        monkeypatch, [MinerEndpoint(hotkey="miner-unknown", uid=1, base_url="http://u.local")]
    )
    code = main(
        [
            "--benchmark",
            str(_case_file(tmp_path, malicious_case)),
            "--miners",
            str(_miners_file(tmp_path)),
            "--records",
            str(tmp_path / "records"),
            "--netuid",
            "1",
            "--network",
            "test",
        ]
    )
    assert code == 1
    assert "no valid miner responses" in capsys.readouterr().err


def test_unreachable_network_fails_loudly(monkeypatch, tmp_path, malicious_case):
    """A real client against an unreachable endpoint raises; it never fakes a metagraph."""

    class _Down(BittensorChainClient):
        def metagraph(self, netuid):
            from tracewarden_validator.chain.bittensor_client import BittensorChainError

            raise BittensorChainError("testnet unreachable")

    monkeypatch.setattr(
        "tracewarden_validator.__main__.BittensorChainClient", lambda **kwargs: _Down(network="test")
    )
    with pytest.raises(Exception, match="testnet unreachable"):
        main(
            [
                "--benchmark",
                str(_case_file(tmp_path, malicious_case)),
                "--miners",
                str(_miners_file(tmp_path)),
                "--records",
                str(tmp_path / "records"),
                "--netuid",
            "1",
            "--network",
                "test",
            ]
        )
