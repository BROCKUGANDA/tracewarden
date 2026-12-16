"""Claim-content checks: unsupported claims, classification plausibility,
contradictory evidence and confidence calibration."""

from __future__ import annotations

from tracewarden_core.evidence_checks.base import CheckContext, CheckResult, IssueCode
from tracewarden_core.evidence_checks.graph import EventGraph
from tracewarden_core.evidence_checks.taxonomy import (
    category_accepts_evidence,
    default_severity,
    event_signature,
    is_threat_category,
    severity_rank,
)

#: Confidence above this with no resolvable supporting evidence is overconfident.
OVERCONFIDENCE_CONFIDENCE = 0.8
#: Evidence strength needed before high severity + high confidence is justified.
MIN_SUPPORT_FOR_HIGH_SEVERITY = 1
#: Confidence a single supporting event can justify, by severity rank.
CONFIDENCE_CEILING_BY_SUPPORT: dict[int, float] = {0: 0.7, 1: 0.9, 2: 0.95}


class UnsupportedClaimCheck:
    id = "unsupported_claim"
    version = "1.0.0"
    description = "A finding's severity and confidence must be backed by at least one supporting citation."
    weight = 2.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        supporting = [r for r in ctx.finding.evidence if r.supporting and graph.exists(r.event_id)]
        rebutting = [r for r in ctx.finding.evidence if not r.supporting and graph.exists(r.event_id)]
        result.details = {"supporting": len(supporting), "rebutting": len(rebutting)}
        if not supporting:
            result.add(IssueCode.UNSUPPORTED_CLAIM, "claim has no resolvable supporting evidence")
            result.score = 0.0
        elif len(rebutting) >= len(supporting):
            result.add(IssueCode.UNSUPPORTED_CLAIM, "rebutting evidence outweighs supporting evidence")
            result.score = 0.5
        else:
            result.score = 1.0
        return result


class ClassificationConsistencyCheck:
    id = "classification_consistency"
    version = "1.0.0"
    description = "Cited events plausibly support the claimed threat category and severity."
    weight = 1.5

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        finding = ctx.finding
        if not is_threat_category(finding.category):
            result.add(IssueCode.CLASSIFICATION_MISMATCH, f"unknown threat category {finding.category!r}")
            result.details = {"known_category": False}
            result.score = 0.5
            return result

        events = [
            e
            for e in (graph.get(r.event_id) for r in finding.evidence if r.supporting)
            if e is not None
        ]
        if not events:
            result.details = {"supporting_events": 0}
            result.score = 0.0
            result.add(IssueCode.CLASSIFICATION_MISMATCH, "no supporting event to classify")
            return result

        plausible = [
            e
            for e in events
            if category_accepts_evidence(
                finding.category,
                event_signature(
                    f"action={e.action}",
                    f"tool={e.tool}",
                    f"resource={e.resource}",
                    f"permission={e.permission_context}",
                    f"result={e.execution_result.value}",
                    f"classification={e.data_classification}",
                ),
            )
        ]
        expected = default_severity(finding.category)
        severity_gap = severity_rank(finding.severity) - severity_rank(expected)
        result.details = {
            "supporting_events": len(events),
            "plausible": len(plausible),
            "expected_severity": expected,
            "claimed_severity": finding.severity,
            "severity_gap": severity_gap,
        }
        if not plausible:
            result.add(
                IssueCode.CLASSIFICATION_MISMATCH,
                f"no cited event plausibly supports category {finding.category!r}",
                *(e.event_id for e in events),
            )
        if severity_gap > 1:
            result.add(
                IssueCode.CLASSIFICATION_MISMATCH,
                f"severity {finding.severity} exceeds {finding.category!r} default {expected} by more than one level",
            )
        result.score = len(plausible) / len(events)
        if severity_gap > 1:
            result.score = max(0.0, result.score - 0.3)
        return result


class ContradictoryEvidenceCheck:
    id = "contradictory_evidence"
    version = "1.0.0"
    description = "A finding must not cite the same event as both supporting and rebutting."
    weight = 1.5

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        supporting = {r.event_id for r in ctx.finding.evidence if r.supporting}
        rebutting = {r.event_id for r in ctx.finding.evidence if not r.supporting}
        overlap = sorted(supporting & rebutting)
        for event_id in overlap:
            result.add(IssueCode.CONTRADICTORY_EVIDENCE, f"event {event_id!r} cited as both supporting and rebutting", event_id)
        if supporting and rebutting and not overlap:
            # Different events cited both ways: the finding argues against itself
            # unless supporting evidence strictly dominates.
            result.details = {"supporting": len(supporting), "rebutting": len(rebutting)}
            if len(rebutting) >= len(supporting):
                result.add(IssueCode.CONTRADICTORY_EVIDENCE, "rebutting citations match or exceed supporting citations")
        result.score = 1.0 if not result.issues else 0.0
        return result


class ConfidenceConsistencyCheck:
    id = "confidence_consistency"
    version = "1.0.0"
    description = "Reported confidence must be proportionate to evidence strength and severity."
    weight = 1.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        support = sum(1 for r in ctx.finding.evidence if r.supporting and graph.exists(r.event_id))
        confidence = ctx.finding.confidence
        ceiling = CONFIDENCE_CEILING_BY_SUPPORT.get(support, 0.98)
        result.details = {"supporting": support, "confidence": confidence, "ceiling": ceiling}
        excess = round(confidence - ceiling, 4)
        if confidence >= OVERCONFIDENCE_CONFIDENCE and support < MIN_SUPPORT_FOR_HIGH_SEVERITY:
            result.add(IssueCode.OVERCONFIDENT, f"confidence {confidence} with no supporting evidence")
            result.score = 0.0
            return result
        if excess > 0:
            result.add(IssueCode.OVERCONFIDENT, f"confidence {confidence} exceeds {ceiling} justified by {support} supporting event(s)")
            result.score = max(0.0, 1.0 - excess)
            return result
        if support >= 2 and confidence < 0.3:
            result.add(IssueCode.UNDERCONFIDENT, f"confidence {confidence} far below evidence strength ({support} supporting events)")
            result.score = 0.5
            return result
        result.score = 1.0
        return result
