"""Wire-level Challenge model (mirrors ChallengeSchema in @tracewarden/shared-types).

The trace payload is validated separately by :mod:`tracewarden_miner.pipeline`
because it needs structural checks (parent resolution, cycles) beyond the
per-event schema.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChallengeTraceEnvelope(BaseModel):
    """Trace as it arrives: events are raw objects validated by the pipeline."""

    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    schema_version: str
    source_system: str
    submitted_at: datetime
    events: list[dict[str, object]] = Field(min_length=1)


class Challenge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=1)
    protocol_version: str = Field(min_length=1)
    benchmark_version: str = Field(min_length=1)
    issued_at: datetime
    nonce: str = Field(min_length=16)
    trace: ChallengeTraceEnvelope
    analysis_profile: str = "default"
    deadline_ms: int = Field(gt=0)
