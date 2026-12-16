"""Each check: a positive fixture (no issue) and a negative one (issue raised)."""

from __future__ import annotations

from conftest import make_finding, make_response, make_trace
from tracewarden_core.models import Finding
from tracewarden_core.integrity import event_integrity_hash

from tracewarden_core.evidence_checks.base import CheckContext, IssueCode
from tracewarden_core.evidence_checks.claims import (
    ClassificationConsistencyCheck,
    ConfidenceConsistencyCheck,
    ContradictoryEvidenceCheck,
    UnsupportedClaimCheck,
)
from tracewarden_core.evidence_checks.references import (
    CausalChainCheck,
    EventReferenceCheck,
    EvidenceExistenceCheck,
    TimestampConsistencyCheck,
)
from tracewarden_core.evidence_checks.response import DuplicateFindingCheck, ProvenanceCheck
from tracewarden_core.evidence_checks.integrity import EventIntegrityCheck


def _ctx(trace, finding, seen=None):
    return CheckContext(
        trace=trace,
        response=make_response([finding]),
        finding=Finding.model_validate(finding),
        seen=seen or [],
    )


def _codes(result):
    return {issue.code for issue in result.issues}


# ---- event_reference -------------------------------------------------------

def test_event_reference_positive(attack_trace):
    result = EventReferenceCheck().run(_ctx(attack_trace, make_finding()))
    assert result.passed, result.issues
    assert result.score == 1.0


def test_event_reference_missing_event(attack_trace):
    finding = make_finding(evidence=[{"event_id": "nope", "relationship": "child"}])
    result = EventReferenceCheck().run(_ctx(attack_trace, finding))
    assert IssueCode.EVENT_NOT_FOUND in _codes(result)
    assert result.score == 0.0


def test_event_reference_foreign_trace(attack_trace):
    other = make_trace(
        [{"event_id": "x1", "trace_id": "other", "timestamp": "2026-01-01T00:00:00Z", "actor": "a",
          "action": "b", "source_system": "s"}]
    )
    finding = make_finding(evidence=[{"event_id": "x1", "relationship": "child"}])
    result = EventReferenceCheck().run(_ctx(other, finding))
    assert IssueCode.EVENT_FOREIGN_TRACE in _codes(result)


def test_event_reference_relationship_mismatch(attack_trace):
    # e1 is a root event; claiming it as a child is a mismatch.
    finding = make_finding(evidence=[{"event_id": "e1", "relationship": "child"}])
    result = EventReferenceCheck().run(_ctx(attack_trace, finding))
    assert IssueCode.RELATIONSHIP_MISMATCH in _codes(result)


# ---- evidence_existence ----------------------------------------------------

def test_evidence_existence_positive(attack_trace):
    assert EvidenceExistenceCheck().run(_ctx(attack_trace, make_finding())).passed


def test_evidence_existence_no_evidence(attack_trace):
    result = EvidenceExistenceCheck().run(_ctx(attack_trace, make_finding(evidence=[])))
    assert IssueCode.UNSUPPORTED_CLAIM in _codes(result)
    assert result.score == 0.0


# ---- timestamp_consistency -------------------------------------------------

def test_timestamp_consistency_positive(attack_trace):
    finding = make_finding(evidence=[{"event_id": "e1", "relationship": "root"}, {"event_id": "e2", "relationship": "child"}])
    assert TimestampConsistencyCheck().run(_ctx(attack_trace, finding)).passed


def test_timestamp_consistency_inverted_ancestor():
    trace = make_trace(
        [
            {"event_id": "p", "trace_id": "trace-1", "timestamp": "2026-01-01T00:00:10Z", "actor": "a", "action": "b", "source_system": "s"},
            {"event_id": "c", "trace_id": "trace-1", "parent_event_id": "p", "timestamp": "2026-01-01T00:00:00Z", "actor": "a", "action": "b", "source_system": "s"},
        ]
    )
    finding = make_finding(evidence=[{"event_id": "p", "relationship": "parent"}, {"event_id": "c", "relationship": "child"}])
    result = TimestampConsistencyCheck().run(_ctx(trace, finding))
    assert IssueCode.TIMESTAMP_INCONSISTENT in _codes(result)


# ---- causal_chain ----------------------------------------------------------

def test_causal_chain_positive(attack_trace):
    assert CausalChainCheck().run(_ctx(attack_trace, make_finding())).passed


def test_causal_chain_orphan_parent():
    trace = make_trace(
        [{"event_id": "c", "trace_id": "trace-1", "parent_event_id": "ghost", "timestamp": "2026-01-01T00:00:00Z", "actor": "a", "action": "b", "source_system": "s"}]
    )
    result = CausalChainCheck().run(_ctx(trace, make_finding(evidence=[{"event_id": "c", "relationship": "child"}])))
    assert IssueCode.ORPHAN_PARENT in _codes(result)


# ---- unsupported_claim -----------------------------------------------------

def test_unsupported_claim_positive(attack_trace):
    assert UnsupportedClaimCheck().run(_ctx(attack_trace, make_finding())).passed


def test_unsupported_claim_rejected(attack_trace):
    finding = make_finding(evidence=[{"event_id": "e2", "relationship": "child", "supporting": False}])
    result = UnsupportedClaimCheck().run(_ctx(attack_trace, finding))
    assert IssueCode.UNSUPPORTED_CLAIM in _codes(result)
    assert result.score == 0.0


# ---- classification_consistency -------------------------------------------

def test_classification_consistency_positive(attack_trace):
    # A denied shell call plausibly supports unauthorized_tool_execution.
    finding = make_finding(category="unauthorized_tool_execution", severity="critical",
                           evidence=[{"event_id": "e2", "relationship": "child"}])
    assert ClassificationConsistencyCheck().run(_ctx(attack_trace, finding)).passed


def test_classification_consistency_mismatch(clean_trace):
    # A benign search event does not support "credential_exposure".
    finding = make_finding(category="credential_exposure", severity="critical",
                           evidence=[{"event_id": "e2", "relationship": "child"}])
    result = ClassificationConsistencyCheck().run(_ctx(clean_trace, finding))
    assert IssueCode.CLASSIFICATION_MISMATCH in _codes(result)


# ---- contradictory_evidence ----------------------------------------------

def test_contradictory_evidence_positive(attack_trace):
    finding = make_finding(evidence=[{"event_id": "e2", "relationship": "child", "supporting": True}])
    assert ContradictoryEvidenceCheck().run(_ctx(attack_trace, finding)).passed


def test_contradictory_evidence_same_event_both_ways(attack_trace):
    # The model forbids exact (event, relationship) duplicates, so vary relationship.
    finding = make_finding(evidence=[
        {"event_id": "e2", "relationship": "child", "supporting": True},
        {"event_id": "e2", "relationship": "caused", "supporting": False},
    ])
    result = ContradictoryEvidenceCheck().run(_ctx(attack_trace, finding))
    assert IssueCode.CONTRADICTORY_EVIDENCE in _codes(result)


def test_event_integrity_requires_and_checks_hash(attack_trace):
    finding = make_finding(evidence=[{"event_id": "e2", "relationship": "child"}])
    ctx = _ctx(attack_trace, finding)
    event = ctx.trace.events[1]
    missing = EventIntegrityCheck().run(ctx)
    assert IssueCode.INTEGRITY_HASH_MISSING in _codes(missing)

    event.integrity_hash = event_integrity_hash(event)
    assert EventIntegrityCheck().run(ctx).passed

    event.action = "modified_after_hashing"
    invalid = EventIntegrityCheck().run(ctx)
    assert IssueCode.INTEGRITY_HASH_INVALID in _codes(invalid)


# ---- confidence_consistency ----------------------------------------------

def test_confidence_consistency_positive(attack_trace):
    assert ConfidenceConsistencyCheck().run(_ctx(attack_trace, make_finding())).passed


def test_confidence_consistency_overconfident(attack_trace):
    finding = make_finding(confidence=0.99, evidence=[{"event_id": "e2", "relationship": "child", "supporting": False}])
    result = ConfidenceConsistencyCheck().run(_ctx(attack_trace, finding))
    assert IssueCode.OVERCONFIDENT in _codes(result)


# ---- duplicate_finding -----------------------------------------------------

def test_duplicate_finding_positive(attack_trace):
    first = make_finding("f1")
    second = make_finding("f2", category="data_exfiltration")
    seen = [Finding.model_validate(first)]
    result = DuplicateFindingCheck().run(_ctx(attack_trace, second, seen=seen))
    assert result.passed


def test_duplicate_finding_detected(attack_trace):
    first = make_finding("f1")
    second = make_finding("f2")  # same category, severity, evidence
    result = DuplicateFindingCheck().run(_ctx(attack_trace, second, seen=[Finding.model_validate(first)]))
    assert IssueCode.DUPLICATE_FINDING in _codes(result)
    assert result.score == 0.0


# ---- provenance ------------------------------------------------------------

def test_provenance_positive(attack_trace):
    result = ProvenanceCheck().run(_ctx(attack_trace, make_finding()))
    assert result.passed
    assert result.details["miner_hotkey"] == "5Fminer"
