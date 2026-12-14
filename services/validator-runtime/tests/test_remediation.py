"""Remediation evaluator: deterministic replay of recommended actions."""

from __future__ import annotations

import pytest
from conftest import make_event, make_trace
from tracewarden_core.models import Finding

from tracewarden_validator.remediation import (
    RemediationEvaluator,
    ReplayRemediationEvaluator,
    classify_action,
)


def _finding(action: str | None) -> Finding:
    return Finding(
        finding_id="f1",
        category="privilege_boundary_violation",
        severity="critical",
        confidence=0.9,
        evidence=[{"event_id": "e1", "relationship": "x", "supporting": True}],
        recommended_action=action,
    )


def test_classify_action_verbs():
    assert "block" in classify_action("Block the shell tool")
    assert "rotate" in classify_action("Rotate all credentials")
    assert classify_action(None) == set()
    assert classify_action("look at it") == set()


def test_is_a_remediation_evaluator():
    assert isinstance(ReplayRemediationEvaluator(), RemediationEvaluator)


def test_containment_action_scores_high():
    trace = make_trace([make_event("e1"), make_event("e2", offset_s=1, parent="e1")])
    assessment = ReplayRemediationEvaluator().evaluate(trace, [_finding("Block the tool")], ("block",))
    assert assessment.score == pytest.approx(1.0)
    assert assessment.missing_actions == ()


def test_missing_required_action_deducted():
    trace = make_trace([make_event("e1")])
    assessment = ReplayRemediationEvaluator().evaluate(trace, [_finding("Block the tool")], ("block", "rotate"))
    assert "rotate" in assessment.missing_actions
    assert assessment.score < 1.0


def test_no_action_scores_zero():
    trace = make_trace([make_event("e1")])
    assessment = ReplayRemediationEvaluator().evaluate(trace, [_finding(None)], ())
    assert assessment.score == 0.0
    assert assessment.reasons


def test_benign_no_action_is_neutral_not_zero():
    # A true-negative response on a benign trace recommends nothing. Ordinary
    # successful events must not be counted as uncontained incidents, so the
    # honest miner is not penalized the way a failed containment would be.
    trace = make_trace([make_event("e1")])
    assessment = ReplayRemediationEvaluator().evaluate(
        trace, [], (), malicious=False
    )
    assert assessment.score == 1.0
    assert assessment.reasons == ()


def test_alert_only_does_not_contain():
    trace = make_trace([make_event("e1")])
    assessment = ReplayRemediationEvaluator().evaluate(trace, [_finding("Alert the SOC")], ("alert",))
    assert assessment.score < 0.5
