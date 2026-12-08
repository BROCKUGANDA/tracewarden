"""Request/response schemas for the verification API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from tracewarden_core.models import MinerResponse, Trace

from tracewarden_evidence.verdicts import ResponseVerdict


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace: Trace
    response: MinerResponse
    #: Optional provenance metadata supplied by the caller.
    model_version: str | None = None
    benchmark_version: str | None = None
    #: Reuse an existing run id (e.g. when retrying); a new one is minted otherwise.
    run_id: str | None = None


class VerifyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: ResponseVerdict
    checks_run: list[str] = Field(default_factory=list)
