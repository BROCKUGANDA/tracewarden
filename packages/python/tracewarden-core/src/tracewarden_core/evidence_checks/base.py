"""Check framework: a check inspects one finding against its trace and
returns structured issues. Checks never raise for bad miner input; they
report it."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import ClassVar, Protocol

from tracewarden_core.models import Finding, MinerResponse, Trace


class IssueCode(StrEnum):
    EVENT_NOT_FOUND = "event_not_found"
    EVENT_FOREIGN_TRACE = "event_foreign_trace"
    RELATIONSHIP_MISMATCH = "relationship_mismatch"
    EVIDENCE_UNRESOLVED = "evidence_unresolved"
    TIMESTAMP_INCONSISTENT = "timestamp_inconsistent"
    CAUSAL_ORDER_VIOLATION = "causal_order_violation"
    ORPHAN_PARENT = "orphan_parent"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    CLASSIFICATION_MISMATCH = "classification_mismatch"
    CONTRADICTORY_EVIDENCE = "contradictory_evidence"
    OVERCONFIDENT = "overconfident"
    UNDERCONFIDENT = "underconfident"
    DUPLICATE_FINDING = "duplicate_finding"
    PROVENANCE_MISSING = "provenance_missing"
    INTEGRITY_HASH_MISSING = "integrity_hash_missing"
    INTEGRITY_HASH_INVALID = "integrity_hash_invalid"


@dataclass(frozen=True)
class CheckIssue:
    code: IssueCode
    message: str
    event_ids: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {"code": self.code.value, "message": self.message, "event_ids": list(self.event_ids)}


@dataclass
class CheckContext:
    trace: Trace
    response: MinerResponse
    finding: Finding
    #: Findings already verified in this response (for duplicate detection).
    seen: list[Finding] = field(default_factory=list)

    def events_by_id(self) -> dict[str, object]:
        return {e.event_id: e for e in self.trace.events}


@dataclass
class CheckResult:
    issues: list[CheckIssue] = field(default_factory=list)
    #: 0..1: how well this check's concerns are satisfied.
    score: float = 1.0
    #: Machine-readable measurements the check produced.
    details: dict[str, object] = field(default_factory=dict)

    def add(self, code: IssueCode, message: str, *event_ids: str) -> None:
        self.issues.append(CheckIssue(code, message, tuple(event_ids)))

    @property
    def passed(self) -> bool:
        return not self.issues


class Check(Protocol):
    #: Stable id, e.g. "event_reference".
    id: str
    #: Semver of this check's behaviour; bump when its logic changes.
    version: str
    #: Human description.
    description: str
    #: Weight in the finding's check score.
    weight: float

    def run(self, ctx: CheckContext) -> CheckResult: ...
