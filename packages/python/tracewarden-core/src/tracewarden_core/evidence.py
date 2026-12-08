"""Evidence verification: do a miner's findings actually point at real,
consistent events in the trace?

This is the differentiator: a plausible narrative without grounded
evidence must not earn full credit.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from tracewarden_core.models import Finding, MinerResponse, Trace, VerificationStatus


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
