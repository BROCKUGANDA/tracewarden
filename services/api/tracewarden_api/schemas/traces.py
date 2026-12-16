"""Trace ingestion, analysis and findings schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from tracewarden_core import TraceEvent as CoreTraceEvent

from tracewarden_api.commercial.webhook_security import validate_webhook_destination
from tracewarden_api.schemas.common import TimestampedModel


class TraceIngestRequest(BaseModel):
    """A trace plus optional miner response to ingest for analysis."""

    trace: dict[str, Any] = Field(description="Trace document (validated against tracewarden-core).")
    miner_response: dict[str, Any] | None = Field(
        default=None, description="Optional miner response to verify against the trace."
    )
    project_id: str | None = None
    environment_id: str | None = None
    agent_id: str | None = None


class AdapterTraceIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adapter: str = Field(min_length=1, max_length=64, pattern="^[a-z][a-z0-9._-]*$")
    payload: dict[str, Any]
    trace_id: str | None = Field(default=None, min_length=1, max_length=128)
    source_system: str | None = Field(default=None, min_length=1, max_length=128)
    schema_version: str | None = Field(default=None, min_length=1, max_length=32)
    data_classification: str | None = Field(default=None, min_length=1, max_length=64)
    project_id: str | None = None
    environment_id: str | None = None
    agent_id: str | None = None


class TraceEventOut(CoreTraceEvent):
    pass


class TraceOut(TimestampedModel):
    trace_id: str
    schema_version: str
    source_system: str
    project_id: str | None
    environment_id: str | None
    agent_id: str | None = None
    submitted_at: datetime
    received_at: datetime
    event_count: int


class AdapterTraceIngestOut(BaseModel):
    trace: TraceOut
    normalization: dict[str, Any]
    replayed: bool


class TraceDetailOut(TraceOut):
    events: list[TraceEventOut]


class AnalysisCreateRequest(BaseModel):
    trace_record_id: str
    miner_response_id: str | None = None
    backend: str = "local-core"


class AnalysisTaskOut(TimestampedModel):
    trace_record_id: str
    miner_response_id: str | None
    backend: str
    status: str
    requested_by_user_id: str | None
    started_at: datetime | None
    completed_at: datetime | None
    error_code: str | None
    error_detail: str | None
    result_summary: dict[str, Any] | None


class EvidenceRefOut(BaseModel):
    id: str
    event_id: str
    relationship: str
    supporting: bool
    resolved: bool


class FindingOut(TimestampedModel):
    finding_ref: str
    trace_record_id: str
    analysis_task_id: str | None
    category: str
    severity: str
    confidence: float
    verification_status: str
    summary: str
    policy_reference: str | None
    recommended_action: str | None


class FindingDetailOut(FindingOut):
    evidence: list[EvidenceRefOut]


class EvaluationResultOut(TimestampedModel):
    miner_response_id: str | None
    miner_id: str | None = None
    benchmark_version_id: str | None = None
    evidence_score: float
    detection_score: float | None
    calibration_score: float | None
    false_positive_score: float | None
    latency_reliability: float | None
    composite: float
    details: dict[str, Any]


class EvaluationHistoryOut(EvaluationResultOut):
    """An evaluation with the miner identity joined for the research views."""

    miner_hotkey: str | None = None
    miner_display_name: str | None = None


class BenchmarkDatasetOut(TimestampedModel):
    name: str
    slug: str
    description: str
    source: str


class BenchmarkVersionOut(TimestampedModel):
    dataset_id: str
    version: str
    status: str
    case_count: int
    published_at: datetime | None


class PolicyOut(TimestampedModel):
    name: str
    slug: str
    description: str
    is_enabled: bool
    severity_floor: str
    rules: dict[str, Any]


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=80, pattern="^[a-z0-9][a-z0-9-]*$")
    description: str = ""
    severity_floor: Literal["info", "low", "medium", "high", "critical"] = "low"
    rules: dict[str, Any] = Field(default_factory=dict)


class PolicyVersionCreate(BaseModel):
    body: dict[str, Any] = Field(default_factory=dict)


class PolicyVersionOut(TimestampedModel):
    policy_id: str
    version: int
    body: dict[str, Any]
    status: str
    created_by_user_id: str | None


class IncidentOut(TimestampedModel):
    incident_ref: str
    title: str
    severity: str
    status: str
    finding_id: str | None
    assignee_user_id: str | None
    opened_at: datetime
    resolved_at: datetime | None
    summary: str


class IncidentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    severity: Literal["info", "low", "medium", "high", "critical"] = "medium"
    finding_id: str | None = None
    summary: str = ""


class IncidentUpdate(BaseModel):
    status: Literal["open", "acknowledged", "resolved", "closed"] | None = None
    severity: Literal["info", "low", "medium", "high", "critical"] | None = None
    summary: str | None = None


class WebhookCreate(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    events: list[str] = Field(min_length=1)
    description: str = ""

    @field_validator("url")
    @classmethod
    def url_must_be_a_safe_https_destination(cls, value: str) -> str:
        return validate_webhook_destination(value)


class WebhookOut(TimestampedModel):
    url: str
    events: list[str]
    is_active: bool
    description: str
    failure_count: int
    last_delivery_at: datetime | None


class AuditRecordOut(TimestampedModel):
    actor_user_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    request_id: str | None
    detail: dict[str, Any]


class UsageStatOut(BaseModel):
    metric: str
    quantity: int
    records: int


class UsageSummaryOut(BaseModel):
    period_start: datetime | None
    period_end: datetime | None
    metrics: list[UsageStatOut]
    total_records: int


class UsageRecordOut(TimestampedModel):
    event_key: str
    metric: str
    quantity: int
    occurred_at: datetime
    source: str
    resource_type: str | None
    resource_id: str | None
