"""The verification engine: runs the registered checks over each finding
and aggregates versioned verdicts for a miner response."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from tracewarden_core.models import Finding, MinerResponse, Trace, VerificationStatus
from tracewarden_evidence.checks.base import Check, CheckContext
from tracewarden_evidence.checks.claims import (
    ClassificationConsistencyCheck,
    ConfidenceConsistencyCheck,
    ContradictoryEvidenceCheck,
    UnsupportedClaimCheck,
)
from tracewarden_evidence.checks.references import (
    CausalChainCheck,
    EventReferenceCheck,
    EvidenceExistenceCheck,
    TimestampConsistencyCheck,
)
from tracewarden_evidence.checks.response import DuplicateFindingCheck, ProvenanceCheck
from tracewarden_evidence.checks.integrity import EventIntegrityCheck
from tracewarden_evidence.verdicts import (
    CHECKS_VERSION,
    VERIFICATION_SCHEMA_VERSION,
    CheckOutcome,
    FindingVerdict,
    Provenance,
    ResponseVerdict,
)

#: Status decision thresholds on the finding's weighted check score.
VERIFIED_THRESHOLD = 0.8
PARTIAL_THRESHOLD = 0.4


def default_checks() -> list[Check]:
    return [
        EvidenceExistenceCheck(),
        EventIntegrityCheck(),
        EventReferenceCheck(),
        TimestampConsistencyCheck(),
        CausalChainCheck(),
        UnsupportedClaimCheck(),
        ClassificationConsistencyCheck(),
        ContradictoryEvidenceCheck(),
        ConfidenceConsistencyCheck(),
        DuplicateFindingCheck(),
        ProvenanceCheck(),
    ]


@dataclass
class VerificationEngine:
    checks: list[Check] | None = None

    def __post_init__(self) -> None:
        if self.checks is None:
            self.checks = default_checks()

    def verify_finding(self, ctx: CheckContext) -> FindingVerdict:
        outcomes: list[CheckOutcome] = []
        for check in self.checks or []:
            result = check.run(ctx)
            outcomes.append(
                CheckOutcome(
                    check_id=check.id,
                    check_version=check.version,
                    passed=result.passed,
                    score=round(result.score, 4),
                    weight=check.weight,
                    issues=[issue.as_dict() for issue in result.issues],
                    details=result.details,
                )
            )
        total_weight = sum(o.weight for o in outcomes) or 1.0
        score = sum(o.score * o.weight for o in outcomes) / total_weight
        status = _status_for(ctx.finding, outcomes, score)
        reasons = [str(issue["message"]) for o in outcomes for issue in o.issues]
        return FindingVerdict(
            finding_id=ctx.finding.finding_id,
            status=status,
            score=round(score, 4),
            checks=outcomes,
            reasons=reasons,
        )

    def verify_response(
        self,
        trace: Trace,
        response: MinerResponse,
        *,
        run_id: str | None = None,
        model_version: str | None = None,
        benchmark_version: str | None = None,
    ) -> ResponseVerdict:
        run_id = run_id or f"vr-{uuid.uuid4().hex[:12]}"
        verdicts: list[FindingVerdict] = []
        seen: list[Finding] = []
        for finding in response.findings:
            ctx = CheckContext(trace=trace, response=response, finding=finding, seen=list(seen))
            verdicts.append(self.verify_finding(ctx))
            seen.append(finding)
        score = _aggregate_score(verdicts)
        provenance = Provenance(
            miner_hotkey=response.miner_hotkey,
            protocol_version=response.protocol_version,
            model_version=model_version,
            benchmark_version=benchmark_version,
            response_id=response.response_id,
            challenge_id=response.challenge_id,
            verification_run_id=run_id,
        )
        return ResponseVerdict(
            response_id=response.response_id,
            verification_schema_version=VERIFICATION_SCHEMA_VERSION,
            checks_version=CHECKS_VERSION,
            verification_run_id=run_id,
            verdict=_aggregate_verdict(verdicts),
            score=round(score, 4),
            findings=verdicts,
            provenance=provenance,
        )


def _status_for(finding, outcomes: list[CheckOutcome], score: float) -> VerificationStatus:
    codes = {str(issue["code"]) for o in outcomes for issue in o.issues}
    hard_fail = {"contradictory_evidence", "duplicate_finding", "integrity_hash_invalid"} & codes
    unsupported = {"unsupported_claim", "evidence_unresolved", "event_not_found"} & codes
    missing_integrity = "integrity_hash_missing" in codes
    if hard_fail:
        return VerificationStatus.CONTRADICTED
    if unsupported and score < PARTIAL_THRESHOLD:
        return VerificationStatus.UNSUPPORTED
    if missing_integrity and score >= PARTIAL_THRESHOLD:
        return VerificationStatus.PARTIALLY_VERIFIED
    if score >= VERIFIED_THRESHOLD:
        return VerificationStatus.VERIFIED
    if score >= PARTIAL_THRESHOLD:
        return VerificationStatus.PARTIALLY_VERIFIED
    return VerificationStatus.UNSUPPORTED


def _aggregate_score(verdicts: list[FindingVerdict]) -> float:
    if not verdicts:
        return 0.0
    return sum(v.score for v in verdicts) / len(verdicts)


def _aggregate_verdict(verdicts: list[FindingVerdict]) -> str:
    if not verdicts:
        return "unsupported"
    statuses = {v.status for v in verdicts}
    if VerificationStatus.CONTRADICTED in statuses:
        return "contradicted"
    if statuses == {VerificationStatus.VERIFIED}:
        return "verified"
    if VerificationStatus.UNSUPPORTED in statuses and VerificationStatus.VERIFIED not in statuses:
        return "unsupported"
    return "partially_verified"
