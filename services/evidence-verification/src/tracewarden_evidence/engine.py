"""The verification engine: runs the registered checks over each finding
and aggregates versioned verdicts for a miner response."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from tracewarden_core.evidence import verify_finding as core_verify_finding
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
        # Detailed per-check outcomes are diagnostic detail. The canonical
        # status and score come from tracewarden-core's verify_finding so
        # this service, the API backend and the validator can never disagree
        # on the same (response, trace) pair.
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
        canonical = core_verify_finding(ctx.finding, ctx.trace, seen=ctx.seen)
        check_reasons = [str(issue["message"]) for o in outcomes for issue in o.issues]
        reasons = list(canonical.reasons) + [r for r in check_reasons if r not in canonical.reasons]
        return FindingVerdict(
            finding_id=ctx.finding.finding_id,
            status=canonical.status,
            score=round(canonical.credit, 4),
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
