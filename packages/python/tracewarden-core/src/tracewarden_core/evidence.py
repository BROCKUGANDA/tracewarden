"""Evidence verification: do a miner's findings actually point at real,
consistent events in the trace?

This is the differentiator: a plausible narrative without grounded
evidence must not earn full credit.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from pydantic import BaseModel, Field

from tracewarden_core.integrity import verify_event_integrity_hash
from tracewarden_core.models import Finding, MinerResponse, Trace, VerificationStatus

#: Bump when the canonical check set or any check's behaviour changes.
#: 1.2.0: integrity-hash-invalid and duplicate-finding became canonical
#: CONTRADICTED conditions in ``verify_finding``.
#: 1.3.0: the full 11-check set (``tracewarden_core.evidence_checks``) is
#: canonical in ``verify_finding`` when a response context is supplied:
#: hard-fail codes zero the credit, the adjusted detailed score scales
#: reference credit, and any check issue caps VERIFIED at
#: PARTIALLY_VERIFIED. A missing integrity hash alone also caps at
#: PARTIALLY_VERIFIED but does not reduce the detailed score (unknown is
#: not invalid).
CHECKS_VERSION = "1.3.0"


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
    #: Weighted mean of the detailed checks (missing-integrity treated as
    #: neutral 1.0). 1.0 when no detailed context was supplied.
    detailed_score: float = 1.0
    #: Structured issues from the detailed checks: {code, message, event_ids}.
    check_issues: list[dict] = Field(default_factory=list)
    #: Per-check outcomes: {check_id, check_version, passed, score, weight, issues, details}.
    check_outcomes: list[dict] = Field(default_factory=list)
    #: True when a hard-fail check (contradictory / duplicate / integrity
    #: invalid) fired; credit is zero regardless of resolvable references.
    hard_fail: bool = False

    @property
    def credit(self) -> float:
        """0..1 credit: reference credit scaled by the detailed score."""
        if self.hard_fail:
            return 0.0
        total = self.valid_refs + len(self.missing_refs) + len(self.contradictory_refs)
        if total == 0:
            return 0.0
        matched = self.valid_refs - len(self.contradictory_refs)
        ref_credit = max(0.0, matched / total)
        return max(0.0, min(1.0, ref_credit * self.detailed_score))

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


def _finding_claim_key(finding: Finding) -> tuple[str, str, frozenset[str]]:
    """Identity of a finding's *claim*: category + severity + cited events."""
    return (
        finding.category,
        finding.severity.value,
        frozenset(r.event_id for r in finding.evidence),
    )


_HARD_FAIL_CODES = frozenset({"contradictory_evidence", "duplicate_finding", "integrity_hash_invalid"})


def _run_detailed_checks(
    finding: Finding, trace: Trace, response: MinerResponse, seen: Sequence[Finding]
) -> tuple[float, list[dict], bool, list[dict]]:
    """Run the canonical 11-check set.

    Returns (adjusted score, issues, hard_fail, per-check outcomes).
    The integrity check scoring 0 purely because hashes are *missing* is
    treated as neutral (1.0) for the adjusted score: unknown is not invalid.
    An *invalid* hash keeps its 0 and hard-fails via its issue code.
    """
    from tracewarden_core.evidence_checks import default_checks
    from tracewarden_core.evidence_checks.base import CheckContext

    ctx = CheckContext(trace=trace, response=response, finding=finding, seen=list(seen))
    issues: list[dict] = []
    outcomes: list[dict] = []
    weighted = 0.0
    total_weight = 0.0
    hard_fail = False
    for check in default_checks():
        result = check.run(ctx)
        score = result.score
        if check.id == "event_integrity" and result.details.get("invalid", 0) == 0:
            score = 1.0
        weighted += score * check.weight
        total_weight += check.weight
        outcomes.append(
            {
                "check_id": check.id,
                "check_version": check.version,
                "passed": result.passed,
                "score": round(score, 4),
                "weight": check.weight,
                "issues": [issue.as_dict() for issue in result.issues],
                "details": result.details,
            }
        )
        for issue in result.issues:
            issues.append(issue.as_dict())
            if issue.code.value in _HARD_FAIL_CODES:
                hard_fail = True
    adjusted = weighted / total_weight if total_weight else 1.0
    return adjusted, issues, hard_fail, outcomes


def verify_finding(
    finding: Finding,
    trace: Trace,
    *,
    seen: Sequence[Finding] = (),
    response: MinerResponse | None = None,
) -> FindingVerification:
    """Verify one finding against the trace (canonical checks, CHECKS_VERSION).

    Beyond reference resolution this applies, canonically:
    - integrity: a cited event whose ``integrity_hash`` is present but does
      not match its canonical contents contradicts the finding;
    - duplicate: a finding restating an earlier finding's claim (category,
      severity, cited events) under a new id is contradicted;
    - when ``response`` is supplied, the full 11-check set
      (``tracewarden_core.evidence_checks``) also runs: hard-fail codes
      zero the credit, the adjusted detailed score scales reference
      credit, and any issue caps VERIFIED at PARTIALLY_VERIFIED.
    """
    events_by_id = {e.event_id: e for e in trace.events}
    result = FindingVerification(finding_id=finding.finding_id, status=VerificationStatus.PENDING)

    if not finding.evidence:
        result.status = VerificationStatus.UNSUPPORTED
        result.reasons.append("finding cites no evidence")
        return result

    integrity_invalid = False
    for ref in finding.evidence:
        event = events_by_id.get(ref.event_id)
        if event is None:
            result.missing_refs.append(ref.event_id)
        elif event.integrity_hash is not None and not verify_event_integrity_hash(event):
            integrity_invalid = True
            if ref.event_id not in result.contradictory_refs:
                result.contradictory_refs.append(ref.event_id)
            result.reasons.append(
                f"event {ref.event_id!r} integrity hash does not match its contents"
            )
        else:
            result.valid_refs += 1

    # Internal consistency: confidence must not exceed what a single
    # supporting reference can justify when the claim is high severity.
    if finding.severity.rank >= 3 and finding.confidence > 0.9 and result.valid_refs < 1:
        if finding.finding_id not in result.contradictory_refs:
            result.contradictory_refs.append(finding.finding_id)
        result.reasons.append("high severity + high confidence with no valid evidence")

    duplicate_of: str | None = None
    claim_key = _finding_claim_key(finding)
    for other in seen:
        if _finding_claim_key(other) == claim_key:
            duplicate_of = other.finding_id
            break
    if duplicate_of is not None:
        if finding.finding_id not in result.contradictory_refs:
            result.contradictory_refs.append(finding.finding_id)
        result.reasons.append(f"finding duplicates {duplicate_of!r}")

    if integrity_invalid or duplicate_of is not None:
        result.status = VerificationStatus.CONTRADICTED
        result.hard_fail = True
    elif result.missing_refs and result.valid_refs:
        result.status = VerificationStatus.PARTIALLY_VERIFIED
        result.reasons.append(f"{len(result.missing_refs)} evidence reference(s) not found in trace")
    elif result.missing_refs:
        result.status = VerificationStatus.UNSUPPORTED
        result.reasons.append("no evidence reference resolves to a trace event")
    elif result.contradictory_refs:
        result.status = VerificationStatus.CONTRADICTED
    else:
        result.status = VerificationStatus.VERIFIED

    if response is not None:
        adjusted, issues, hard_fail, outcomes = _run_detailed_checks(finding, trace, response, seen)
        result.detailed_score = adjusted
        result.check_issues = issues
        result.check_outcomes = outcomes
        for issue in issues:
            message = str(issue.get("message", ""))
            if message and message not in result.reasons:
                result.reasons.append(message)
        if hard_fail:
            result.hard_fail = True
            result.status = VerificationStatus.CONTRADICTED
        elif result.status == VerificationStatus.VERIFIED and issues:
            result.status = VerificationStatus.PARTIALLY_VERIFIED

    return result


def verify_response(response: MinerResponse, trace: Trace) -> EvidenceVerification:
    verification = EvidenceVerification(response_id=response.response_id)
    seen: list[Finding] = []
    for finding in response.findings:
        v = verify_finding(finding, trace, seen=seen, response=response)
        verification.findings.append(v)
        finding.verification_status = v.status
        seen.append(finding)
    return verification
