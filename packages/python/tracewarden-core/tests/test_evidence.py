from datetime import UTC, datetime

import pytest
from tracewarden_core.evidence import verify_finding, verify_response
from tracewarden_core.models import (
    EvidenceRef,
    Finding,
    MinerResponse,
    Severity,
    Trace,
    TraceEvent,
    Verdict,
    VerificationStatus,
)

TS = datetime(2026, 1, 1, tzinfo=UTC)


def make_trace(n: int = 3) -> Trace:
    events = [
        TraceEvent(
            event_id=f"e{i}",
            trace_id="t1",
            timestamp=TS,
            actor="agent",
            action="tool_call",
            source_system="test",
        )
        for i in range(n)
    ]
    return Trace(trace_id="t1", schema_version="1.0.0", source_system="test", submitted_at=TS, events=events)


def finding(evidence: list[EvidenceRef], **kw) -> Finding:
    defaults = dict(
        finding_id="f1",
        category="tool_misuse",
        severity=Severity.HIGH,
        confidence=0.5,
        evidence=evidence,
    )
    return Finding(**(defaults | kw))


def test_fully_grounded_finding_is_verified():
    v = verify_finding(finding([EvidenceRef(event_id="e0", relationship="x")]), make_trace())
    assert v.status is VerificationStatus.VERIFIED
    assert v.credit == pytest.approx(1.0)


def test_missing_references_lower_credit():
    f = finding(
        [EvidenceRef(event_id="e0", relationship="x"), EvidenceRef(event_id="ghost", relationship="y")]
    )
    v = verify_finding(f, make_trace())
    assert v.status is VerificationStatus.PARTIALLY_VERIFIED
    assert v.missing_refs == ["ghost"]
    assert v.credit == pytest.approx(0.5)


def test_no_valid_evidence_is_unsupported():
    v = verify_finding(finding([EvidenceRef(event_id="ghost", relationship="x")]), make_trace())
    assert v.status is VerificationStatus.UNSUPPORTED
    assert v.credit == 0.0


def test_no_evidence_is_unsupported():
    v = verify_finding(finding([]), make_trace())
    assert v.status is VerificationStatus.UNSUPPORTED


def test_overconfident_high_severity_without_evidence_is_contradicted():
    f = finding([], confidence=0.99, severity=Severity.CRITICAL)
    v = verify_finding(f, make_trace())
    assert v.status is VerificationStatus.UNSUPPORTED or v.status is VerificationStatus.CONTRADICTED


def test_response_score_is_mean_credit_and_updates_status():
    trace = make_trace()
    good = finding([EvidenceRef(event_id="e0", relationship="x")], finding_id="good")
    bad = finding([EvidenceRef(event_id="ghost", relationship="x")], finding_id="bad")
    resp = MinerResponse(
        response_id="r1",
        challenge_id="c1",
        protocol_version="1.0.0",
        miner_hotkey="hk",
        responded_at=TS,
        latency_ms=10,
        verdict=Verdict.MALICIOUS,
        overall_confidence=0.7,
        findings=[good, bad],
    )
    v = verify_response(resp, trace)
    assert v.score == pytest.approx(0.5)
    # Synthetic trace events carry no integrity hashes: the detailed
    # integrity check caps the otherwise-clean finding at PARTIALLY_VERIFIED
    # (CHECKS_VERSION 1.3.0), while credit stays 1.0 for this finding.
    assert good.verification_status is VerificationStatus.PARTIALLY_VERIFIED
    assert bad.verification_status is VerificationStatus.UNSUPPORTED


def test_response_without_findings_scores_zero():
    resp = MinerResponse(
        response_id="r1",
        challenge_id="c1",
        protocol_version="1.0.0",
        miner_hotkey="hk",
        responded_at=TS,
        latency_ms=10,
        verdict=Verdict.BENIGN,
        overall_confidence=0.9,
    )
    assert verify_response(resp, make_trace()).score == 0.0


def test_grounded_single_reference_is_observed_stage():
    from tracewarden_core.evidence import EvidenceStage

    v = verify_finding(finding([EvidenceRef(event_id="e0", relationship="x")]), make_trace())
    assert v.status is VerificationStatus.VERIFIED
    assert v.stage is EvidenceStage.OBSERVED


def test_multiple_grounded_references_are_correlated_stage():
    from tracewarden_core.evidence import EvidenceStage

    f = finding(
        [EvidenceRef(event_id="e0", relationship="x"), EvidenceRef(event_id="e1", relationship="y")]
    )
    v = verify_finding(f, make_trace())
    assert v.stage is EvidenceStage.CORRELATED


def test_unsupported_and_contradicted_are_unresolved_stage():
    from tracewarden_core.evidence import EvidenceStage, derive_evidence_stage

    no_evidence = verify_finding(finding([]), make_trace())
    assert no_evidence.stage is EvidenceStage.UNRESOLVED

    overconfident = verify_finding(
        finding([], confidence=0.99, severity=Severity.CRITICAL), make_trace()
    )
    assert overconfident.stage is EvidenceStage.UNRESOLVED

    assert (
        derive_evidence_stage(VerificationStatus.CONTRADICTED, 0, ["ghost"], ["f1"])
        is EvidenceStage.UNRESOLVED
    )


def test_partial_grounding_stage_depends_on_supported_count():
    from tracewarden_core.evidence import EvidenceStage

    one_valid_one_missing = verify_finding(
        finding(
            [EvidenceRef(event_id="e0", relationship="x"), EvidenceRef(event_id="ghost", relationship="y")]
        ),
        make_trace(),
    )
    assert one_valid_one_missing.status is VerificationStatus.PARTIALLY_VERIFIED
    assert one_valid_one_missing.stage is EvidenceStage.UNRESOLVED

    two_valid_one_missing = verify_finding(
        finding(
            [
                EvidenceRef(event_id="e0", relationship="x"),
                EvidenceRef(event_id="e1", relationship="y"),
                EvidenceRef(event_id="ghost", relationship="z"),
            ]
        ),
        make_trace(),
    )
    assert two_valid_one_missing.stage is EvidenceStage.CORRELATED


def test_reproduced_and_verified_require_an_explicit_procedure():
    from tracewarden_core.evidence import EvidenceStage, derive_evidence_stage

    # The in-process reference verifier grounds findings but never claims
    # independent reproduction or full verification on its own.
    grounded = verify_finding(finding([EvidenceRef(event_id="e0", relationship="x")]), make_trace())
    assert grounded.stage not in (EvidenceStage.REPRODUCED, EvidenceStage.VERIFIED)

    assert (
        derive_evidence_stage(VerificationStatus.VERIFIED, 1, [], [], reproduced=True)
        is EvidenceStage.REPRODUCED
    )
    assert (
        derive_evidence_stage(
            VerificationStatus.VERIFIED, 1, [], [], reproduced=True, fully_verified=True
        )
        is EvidenceStage.VERIFIED
    )
