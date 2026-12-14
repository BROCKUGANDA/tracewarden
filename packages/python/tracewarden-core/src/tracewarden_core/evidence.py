"""Evidence verification: do a miner's findings actually point at real,
consistent events in the trace?

This is the differentiator: a plausible narrative without grounded
evidence must not earn full credit.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from tracewarden_core.models import Finding, MinerResponse, Trace, VerificationStatus


class EvidenceStage(str, Enum):
    """Maturity of the evidence behind a finding.

    The five stages are deliberately distinct and must never be collapsed
    into one misleading "verified" check. The deterministic reference
    verifier only establishes OBSERVED/CORRELATED grounding in real events;
    REPRODUCED and full VERIFIED require an independent reproduction or the
    out-of-band verification service, which the validator does not perform,
    so they are never inferred from reference checks alone.
    """

    OBSERVED = "observed"
    CORRELATED = "correlated"
    REPRODUCED = "reproduced"
    VERIFIED = "verified"
    UNRESOLVED = "unresolved"


def derive_evidence_stage(
    status: VerificationStatus,
    valid_refs: int,
    missing_refs: list[str] | tuple[str, ...],
    contradictory_refs: list[str] | tuple[str, ...],
    *,
    reproduced: bool = False,
    fully_verified: bool = False,
) -> EvidenceStage:
    """Map reference-verification results to an evidence maturity stage.

    ``reproduced``/``fully_verified`` are explicit opt-ins for an independent
    procedure; the in-process verifier leaves them false, so a grounded but
    unreproduced finding is OBSERVED/CORRELATED rather than fully verified.
    """
    if fully_verified:
        return EvidenceStage.VERIFIED
    if reproduced:
        return EvidenceStage.REPRODUCED
    if status in (
        VerificationStatus.PENDING,
        VerificationStatus.UNSUPPORTED,
        VerificationStatus.CONTRADICTED,
    ):
        return EvidenceStage.UNRESOLVED
    if contradictory_refs or valid_refs < 1:
        return EvidenceStage.UNRESOLVED
    if missing_refs and valid_refs < 2:
        # One grounded reference alongside dangling/missing refs does not
        # substantiate the finding as a whole.
        return EvidenceStage.UNRESOLVED
    if valid_refs >= 2:
        return EvidenceStage.CORRELATED
    return EvidenceStage.OBSERVED


class FindingVerification(BaseModel):
    finding_id: str
    status: VerificationStatus
    valid_refs: int = 0
    missing_refs: list[str] = Field(default_factory=list)
    contradictory_refs: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)

    @property
    def credit(self) -> float:
        """0..1 credit for this finding."""
        total = self.valid_refs + len(self.missing_refs) + len(self.contradictory_refs)
        if total == 0:
            return 0.0
        matched = self.valid_refs - len(self.contradictory_refs)
        return max(0.0, matched / total)

    @property
    def stage(self) -> EvidenceStage:
        """Conservative evidence maturity derived from the verification result."""
        return derive_evidence_stage(
            self.status,
            self.valid_refs,
            self.missing_refs,
            self.contradictory_refs,
        )


class EvidenceVerification(BaseModel):
    response_id: str
    findings: list[FindingVerification] = Field(default_factory=list)

    @property
    def score(self) -> float:
        """Mean per-finding credit; a response with no findings scores 0."""
        if not self.findings:
            return 0.0
        return sum(f.credit for f in self.findings) / len(self.findings)

    @property
    def all_verified(self) -> bool:
        return bool(self.findings) and all(f.status == VerificationStatus.VERIFIED for f in self.findings)


def verify_finding(finding: Finding, trace: Trace) -> FindingVerification:
    ids = trace.event_ids()
    result = FindingVerification(finding_id=finding.finding_id, status=VerificationStatus.PENDING)

    if not finding.evidence:
        result.status = VerificationStatus.UNSUPPORTED
        result.reasons.append("finding cites no evidence")
        return result

    for ref in finding.evidence:
        if ref.event_id in ids:
            result.valid_refs += 1
        else:
            result.missing_refs.append(ref.event_id)

    # Internal consistency: confidence must not exceed what a single
    # supporting reference can justify when the claim is high severity.
    if finding.severity.rank >= 3 and finding.confidence > 0.9 and result.valid_refs < 1:
        result.contradictory_refs.append(finding.finding_id)
        result.reasons.append("high severity + high confidence with no valid evidence")

    if result.missing_refs and result.valid_refs:
        result.status = VerificationStatus.PARTIALLY_VERIFIED
        result.reasons.append(f"{len(result.missing_refs)} evidence reference(s) not found in trace")
    elif result.missing_refs:
        result.status = VerificationStatus.UNSUPPORTED
        result.reasons.append("no evidence reference resolves to a trace event")
    elif result.contradictory_refs:
        result.status = VerificationStatus.CONTRADICTED
    else:
        result.status = VerificationStatus.VERIFIED

    return result


def verify_response(response: MinerResponse, trace: Trace) -> EvidenceVerification:
    verification = EvidenceVerification(response_id=response.response_id)
    for finding in response.findings:
        v = verify_finding(finding, trace)
        verification.findings.append(v)
        finding.verification_status = v.status
    return verification
