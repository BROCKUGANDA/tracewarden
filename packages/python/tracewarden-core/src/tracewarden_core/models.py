"""Pydantic models mirroring the TypeScript contracts in @tracewarden/shared-types."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

    @property
    def rank(self) -> int:
        return _SEVERITY_ORDER.index(self)


_SEVERITY_ORDER = [Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]


class Verdict(StrEnum):
    MALICIOUS = "malicious"
    BENIGN = "benign"
    INCONCLUSIVE = "inconclusive"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"


class ExecutionResult(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    parent_event_id: str | None = None
    timestamp: datetime
    actor: str = Field(min_length=1)
    action: str = Field(min_length=1)
    tool: str | None = None
    resource: str | None = None
    permission_context: str | None = None
    input_ref: str | None = None
    output_ref: str | None = None
    execution_result: ExecutionResult = ExecutionResult.UNKNOWN
    source_system: str = Field(min_length=1)
    integrity_hash: str | None = None
    data_classification: str = "internal"


class Trace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    schema_version: str
    source_system: str
    submitted_at: datetime
    events: list[TraceEvent] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_event_ids(self) -> Trace:
        ids = [e.event_id for e in self.events]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate event_id in trace")
        return self

    def event_ids(self) -> set[str]:
        return {e.event_id for e in self.events}


class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    relationship: str = Field(min_length=1)
    supporting: bool = True


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    severity: Severity
    confidence: float = Field(ge=0, le=1)
    evidence: list[EvidenceRef] = Field(default_factory=list)
    policy_reference: str | None = None
    recommended_action: str | None = None
    verification_status: VerificationStatus = VerificationStatus.PENDING
    summary: str = ""

    @field_validator("evidence")
    @classmethod
    def _no_duplicate_evidence(cls, evidence: list[EvidenceRef]) -> list[EvidenceRef]:
        seen: set[tuple[str, str]] = set()
        for ref in evidence:
            key = (ref.event_id, ref.relationship)
            if key in seen:
                raise ValueError(f"duplicate evidence reference {key}")
            seen.add(key)
        return evidence


class MinerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_id: str
    challenge_id: str
    protocol_version: str
    miner_hotkey: str
    responded_at: datetime
    latency_ms: int = Field(ge=0)
    verdict: Verdict
    overall_confidence: float = Field(ge=0, le=1)
    findings: list[Finding] = Field(default_factory=list)
    notes: str = ""

    @model_validator(mode="after")
    def _unique_findings(self) -> MinerResponse:
        ids = [f.finding_id for f in self.findings]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate finding_id in response")
        return self


class ScoringWeights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detection: float = 0.30
    evidence: float = 0.20
    remediation: float = 0.20
    calibration: float = 0.15
    false_positive: float = 0.10
    latency_reliability: float = 0.05

    @model_validator(mode="after")
    def _sums_to_one(self) -> ScoringWeights:
        total = sum(self.model_dump().values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"scoring weights must sum to 1.0, got {total}")
        return self

    def as_dict(self) -> dict[str, float]:
        return self.model_dump()


class ScoreComponents(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detection: float = Field(ge=0, le=1)
    evidence: float = Field(ge=0, le=1)
    remediation: float = Field(ge=0, le=1)
    calibration: float = Field(ge=0, le=1)
    false_positive: float = Field(ge=0, le=1)
    latency_reliability: float = Field(ge=0, le=1)
