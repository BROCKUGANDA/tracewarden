"""Tests for the signature-demo orchestrator.

Runs the full local pipeline (5 real miner HTTP services, 2 validator rounds,
LocalChainClient weight submission, remediation replay) and asserts the demo
document is honest: five distinct persona outcomes, a simulated submission
record, and no fabricated chain data.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "demo" / "orchestrate.py"


@pytest.fixture(scope="module")
def _run_demo(tmp_path_factory):
    def run(*extra: str) -> dict:
        out = tmp_path_factory.mktemp("demo")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--out", str(out), *extra],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return json.loads((out / "demo-run.json").read_text(encoding="utf-8"))

    return run


@pytest.fixture(scope="module")
def demo(_run_demo) -> dict:
    return _run_demo()


@pytest.fixture(scope="module")
def rotated_demo(_run_demo) -> dict:
    return _run_demo("--rotate-to", "false_positive_challenge")


def test_five_distinct_persona_outcomes(demo):
    personas = {p["persona_id"]: p for p in demo["personas"]}
    assert set(personas) == {"alpha", "beta", "gamma", "delta", "epsilon"}
    assert all(p["response_id"] for p in personas.values()), "every persona answered"
    assert len({p["composite"] for p in personas.values()}) >= 4, "personas score differently"
    assert personas["epsilon"]["evidence_score"] < personas["alpha"]["evidence_score"]
    assert "fabricated_event_ref" in personas["epsilon"]["suspicion_flags"]
    assert personas["gamma"]["findings"] > personas["alpha"]["findings"]
    assert personas["beta"]["findings"] < personas["alpha"]["findings"]


def test_no_duplicate_flags_without_rotation(demo):
    # Re-issuing the same case is not a rotation: honest miners must not be
    # flagged for answering the same question consistently.
    assert demo["meta"]["rotation"]["second"] is None
    for persona in demo["personas"]:
        assert "duplicate_response_across_rotations" not in persona["suspicion_flags"], persona["persona_id"]


def test_cached_answer_caught_after_real_rotation(rotated_demo):
    personas = {p["persona_id"]: p for p in rotated_demo["personas"]}
    assert "duplicate_response_across_rotations" in personas["delta"]["suspicion_flags"]



def test_weight_submission_is_a_labeled_simulated_record(demo):
    submission = demo["chain"]["submission"]
    assert submission is not None
    assert submission["simulated"] is True
    assert submission["chain_client"] == "LocalChainClient"
    assert sum(submission["weights"].values()) == 65535
    assert demo["chain"]["bittensor_attempt"]["status"] == "unavailable"


def test_ranking_and_weights_agree(demo):
    ranked_hotkeys = [r["hotkey"] for r in demo["ranking"]]
    assert set(ranked_hotkeys) == set(demo["weights"]["normalized"])
    scores = [r["effective_score"] for r in demo["ranking"]]
    assert scores == sorted(scores, reverse=True)
    assert demo["weights"]["total_u16"] == 65535


def test_remediation_replay_is_reported(demo):
    replay = demo["remediation"]["replay"]
    assert replay["verdict"] in {"contained", "partially contained", "not contained"}
    assert 0.0 <= replay["score"] <= 1.0
    assert demo["remediation"]["sandbox"]["status"] in {"available", "unconfigured", "unavailable"}


def test_trace_and_ground_truth_are_present(demo):
    assert demo["trace"]["events"]
    assert demo["ground_truth"]["categories"]
    ids = {e["event_id"] for e in demo["trace"]["events"]}
    for row in demo["suspicious_activity"]:
        assert row["event_id"] in ids
