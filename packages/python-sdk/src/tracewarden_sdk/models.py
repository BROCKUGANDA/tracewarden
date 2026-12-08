"""Response models for the TRACEWARDEN API.

Request payloads reuse the canonical models from ``tracewarden_core``; the
models here describe what the API returns. They mirror the zod schemas in
the TypeScript SDK (``packages/typescript-sdk/src/schemas.ts``).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from tracewarden_core.models import Finding


class Health(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: str
    version: str | None = None


class TraceSubmission(BaseModel):
    model_config = ConfigDict(extra="ignore")

    trace_id: str
    accepted: bool
    event_count: int = Field(ge=0)
    findings: list[Finding] = Field(default_factory=list)


class FindingPage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    items: list[Finding] = Field(default_factory=list)
    next_cursor: str | None = None


class ApiErrorBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    message: str | None = None
    request_id: str | None = None
