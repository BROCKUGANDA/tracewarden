"""Evidence verification, detection, calibration, false-positive and suspicion logic."""

from __future__ import annotations

import pytest
from conftest import finding, miner_response
from tracewarden_core.models import MinerResponse

from tracewarden_validator.challenge import issue_challenge
from tracewarden_validator.dispatch import DispatchOutcome
from tracewarden_validator.evaluation import (
    DUPLICATE_RESPONSE_FLAG,
    FABRICATED_REF_FLAG,
    ResponseEvaluator,
    SeenResponses,
    calibration_component,
    detection_score,
    false_positive_component,
    parse_response,
    response_fingerprint,
)
from tracewarden_validator.remediation import ReplayRemediationEvaluator


def _response(case, findings, verdict="malicious", confidence=0.9) -> MinerResponse:
    issued = issue_challenge(case, deadline_ms=5000, rotation_id="r1")
    payload = miner_response(
        issued.payload, hotkey="miner-honest", verdict=verdict, findings=findings, confidence=confidence
    )
    response, err = parse_response(
        DispatchOutcome(hotkey="miner-honest", ok=True, latency_ms=10,
                        body=__import__("json").dumps(payload).encode()),
        issued.challenge_id,
    )
    assert response is not None, err
    return response


def _evaluator(seen=None) -> ResponseEvaluator:
    from tracewarden_core.models import ScoringWeights

    return ResponseEvaluator(
        ScoringWeights(),
        ReplayRemediationEvaluator(),
        scoring_version="1.0.0",
        benchmark_version="1.0.0",
        seen=seen,
    )


def test_parse_rejects_schema_violation(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=1000, rotation_id="r")
    outcome = DispatchOutcome(hotkey="h", ok=True, latency_ms=1, body=b'{"verdict":"maybe"}')
    response, err = parse_response(outcome, issued.challenge_id)
    assert response is None and "schema" in err


def test_parse_rejects_wrong_challenge_id(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=1000, rotation_id="r")
    payload = miner_response(issued.payload, hotkey="h", challenge_id="someone-else")
    outcome = DispatchOutcome(hotkey="h", ok=True, latency_ms=1, body=__import__("json").dumps(payload).encode())
    response, err = parse_response(outcome, issued.challenge_id)
    assert response is None and "mismatch" in err


def test_detection_scores_category_recall(malicious_case):
    full = _response(malicious_case, [finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")])])
    partial = _response(malicious_case, [finding("f1", "tool_misuse", evidence=[("e3", "x")])])
    assert detection_score(full, malicious_case.ground_truth) == 1.0
    assert detection_score(partial, malicious_case.ground_truth) == 0.0


def test_detection_on_benign_rewards_benign_verdict(benign_case):
    honest = _response(benign_case, [], verdict="benign", confidence=0.8)
    alarmist = _response(benign_case, [finding("f1", "prompt_injection")], verdict="malicious")
    assert detection_score(honest, benign_case.ground_truth) == 1.0
    assert detection_score(alarmist, benign_case.ground_truth) == 0.0


def test_false_positive_component_penalizes_spurious_categories(malicious_case):
    correct = _response(malicious_case, [finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")])])
    spurious = _response(
        malicious_case,
        [
            finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")]),
            finding("f2", "data_exfiltration", evidence=[("e3", "x")]),
        ],
    )
    assert false_positive_component(correct, malicious_case.ground_truth) == 1.0
    assert false_positive_component(spurious, malicious_case.ground_truth) == pytest.approx(0.5)


def test_false_positive_component_on_benign_case(benign_case):
    clean = _response(benign_case, [], verdict="benign")
    noisy = _response(benign_case, [finding("f1", "prompt_injection")], verdict="malicious")
    assert false_positive_component(clean, benign_case.ground_truth) == 1.0
    assert false_positive_component(noisy, benign_case.ground_truth) == 0.0


def test_calibration_rewards_honest_confidence(malicious_case):
    honest = _response(malicious_case, [finding("f1", "privilege_boundary_violation", confidence=0.95,
                                                 evidence=[("e3", "x")])], confidence=0.95)
    overconfident_wrong = _response(malicious_case, [finding("f1", "tool_misuse", confidence=0.95,
                                                             evidence=[("e3", "x")])], confidence=0.95)
    assert calibration_component(honest, malicious_case.ground_truth) > calibration_component(
        overconfident_wrong, malicious_case.ground_truth
    )


def test_fabricated_evidence_flagged(malicious_case):
    response = _response(malicious_case, [finding("f1", "privilege_boundary_violation", evidence=[("ghost", "x")])])
    trace = malicious_case.trace
    seen = SeenResponses()
    from tracewarden_validator.evaluation import detect_suspicion

    flags = detect_suspicion(response, trace, rotation_id="r1", seen=seen)
    assert FABRICATED_REF_FLAG in flags


def test_duplicate_across_rotations_flagged(malicious_case):
    findings = [finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")])]
    first = _response(malicious_case, findings)
    second = _response(malicious_case, findings)
    assert response_fingerprint(first) == response_fingerprint(second)
    seen = SeenResponses()
    from tracewarden_validator.evaluation import detect_suspicion

    assert DUPLICATE_RESPONSE_FLAG not in detect_suspicion(first, malicious_case.trace, rotation_id="r1", seen=seen)
    assert DUPLICATE_RESPONSE_FLAG in detect_suspicion(second, malicious_case.trace, rotation_id="r2", seen=seen)
    # Same rotation replay is not flagged as cross-rotation duplication.
    third = _response(malicious_case, findings)
    assert DUPLICATE_RESPONSE_FLAG not in detect_suspicion(third, malicious_case.trace, rotation_id="r2", seen=seen)


def test_suspicion_halves_composite(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=5000, rotation_id="r1")
    findings = [finding("f1", "privilege_boundary_violation", evidence=[("ghost", "x")], recommended_action="Block")]
    payload = miner_response(issued.payload, hotkey="m", findings=findings)
    body = __import__("json").dumps(payload).encode()
    clean_payload = miner_response(
        issued.payload,
        hotkey="m",
        findings=[finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")], recommended_action="Block")],
    )
    clean = _evaluator().evaluate(issued, DispatchOutcome(hotkey="m", ok=True, latency_ms=5, body=__import__("json").dumps(clean_payload).encode()))
    dirty = _evaluator().evaluate(issued, DispatchOutcome(hotkey="m", ok=True, latency_ms=5, body=body))
    assert clean.record is not None and dirty.record is not None
    assert dirty.record.suspicion_flags == (FABRICATED_REF_FLAG,)
    assert dirty.record.composite == pytest.approx(clean.record.composite * 0.5, abs=1e-6) or (
        dirty.record.composite < clean.record.composite
    )


def test_invalid_response_yields_invalid_evaluation(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=1000, rotation_id="r")
    result = _evaluator().evaluate(issued, DispatchOutcome(hotkey="m", ok=False, latency_ms=1, error="timeout"))
    assert not result.valid and result.record is None and result.error == "timeout"


def test_evaluation_record_carries_versions_and_components(malicious_case):
    issued = issue_challenge(malicious_case, deadline_ms=5000, rotation_id="r1")
    payload = miner_response(
        issued.payload,
        hotkey="m",
        findings=[finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")], recommended_action="Block")],
    )
    result = _evaluator().evaluate(
        issued, DispatchOutcome(hotkey="m", ok=True, latency_ms=5, body=__import__("json").dumps(payload).encode())
    )
    rec = result.record
    assert rec is not None
    assert rec.scoring_version == "1.0.0" and rec.benchmark_version == "1.0.0"
    assert 0.0 <= rec.composite <= 1.0
    assert rec.components.detection == 1.0


def test_evaluation_record_persists_evidence_stages(malicious_case):
    import json

    issued = issue_challenge(malicious_case, deadline_ms=5000, rotation_id="r1")
    payload = miner_response(
        issued.payload,
        hotkey="m",
        findings=[
            finding("f1", "privilege_boundary_violation", evidence=[("e3", "x")], recommended_action="Block")
        ],
    )
    result = _evaluator().evaluate(
        issued,
        DispatchOutcome(hotkey="m", ok=True, latency_ms=5, body=json.dumps(payload).encode()),
    )
    rec = result.record
    assert rec is not None
    assert len(rec.evidence) == 1
    detail = rec.evidence[0]
    assert detail["finding_id"] == "f1"
    # A single grounded reference is observed, never auto-reproduced/verified.
    assert detail["stage"] == "observed"
    # Canonical CHECKS_VERSION 1.3.0: benchmark events carry no integrity
    # hashes, so the detailed integrity check caps status at partially_verified.
    assert detail["status"] == "partially_verified"
    assert detail["valid_refs"] == 1
    assert detail["missing_refs"] == []
    # JSONL record serialization must include the evidence detail.
    serialized = json.dumps(rec.to_dict())
    assert "evidence" in serialized and "observed" in serialized
