"""Versioned verdict objects: per check, per finding, per response."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from tracewarden_core.evidence import CHECKS_VERSION
from tracewarden_core.models import VerificationStatus

#: Bump when the verdict object shape changes (breaking consumers).
VERIFICATION_SCHEMA_VERSION = "1.0.0"
#: Canonical check-set version lives in tracewarden-core (single source).
__all_checks_version__ = CHECKS_VERSION


class CheckOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_id: str
    check_version: str
    passed: bool
    score: float = Field(ge=0, le=1)
    weight: float
    issues: list[dict[str, object]] = Field(default_factory=list)
    details: dict[str, object] = Field(default_factory=dict)


class FindingVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    status: VerificationStatus
    score: float = Field(ge=0, le=1)
    checks: list[CheckOutcome]
    reasons: list[str] = Field(default_factory=list)


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    miner_hotkey: str
    protocol_version: str
    model_version: str | None = None
    benchmark_version: str | None = None
    response_id: str
    challenge_id: str
    verification_run_id: str
    checks_version: str = CHECKS_VERSION
    verification_schema_version: str = VERIFICATION_SCHEMA_VERSION
    verified_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ResponseVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_id: str
    verification_schema_version: str = VERIFICATION_SCHEMA_VERSION
    checks_version: str = CHECKS_VERSION
    verification_run_id: str
    verdict: Literal["verified", "partially_verified", "contradicted", "unsupported"]
    score: float = Field(ge=0, le=1)
    findings: list[FindingVerdict]
    provenance: Provenance
