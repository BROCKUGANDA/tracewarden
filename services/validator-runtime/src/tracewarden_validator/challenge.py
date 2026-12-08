"""Challenge construction and signing from benchmark cases.

The validator turns a benchmark case (trace + ground truth) into a
Challenge, signs the request the way miners verify it, and later scores
the response against the (never-disclosed) ground truth.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from tracewarden_core.models import Trace

from tracewarden_validator.config import BENCHMARK_VERSION


@dataclass(frozen=True)
class GroundTruth:
    """What the benchmark says about a trace. Never sent to the miner."""

    malicious: bool
    categories: frozenset[str] = frozenset()
    #: Expected remediation steps, checked by the remediation evaluator.
    required_actions: tuple[str, ...] = ()
    severity_floor: str | None = None

    def __post_init__(self) -> None:
        if self.malicious and not self.categories:
            raise ValueError("a malicious case must carry at least one category")
        if not self.malicious and self.categories:
            raise ValueError("a benign case cannot carry categories")


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    trace: Trace
    ground_truth: GroundTruth
    benchmark_version: str = BENCHMARK_VERSION
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class IssuedChallenge:
    """A challenge and everything the validator keeps private about it."""

    challenge_id: str
    nonce: str
    case: BenchmarkCase
    payload: dict[str, object]
    deadline_ms: int
    rotation_id: str


def issue_challenge(
    case: BenchmarkCase,
    *,
    deadline_ms: int,
    rotation_id: str,
    protocol_version: str = "1.0.0",
    analysis_profile: str = "default",
    issued_at: datetime | None = None,
) -> IssuedChallenge:
    now = issued_at or datetime.now(timezone.utc)
    challenge_id = f"chal-{uuid.uuid4().hex[:20]}"
    nonce = uuid.uuid4().hex  # 32 chars, >= 16 required
    payload: dict[str, object] = {
        "challenge_id": challenge_id,
        "protocol_version": protocol_version,
        "benchmark_version": case.benchmark_version,
        "issued_at": now.isoformat(),
        "nonce": nonce,
        "trace": case.trace.model_dump(mode="json"),
        "analysis_profile": analysis_profile,
        "deadline_ms": deadline_ms,
    }
    return IssuedChallenge(
        challenge_id=challenge_id,
        nonce=nonce,
        case=case,
        payload=payload,
        deadline_ms=deadline_ms,
        rotation_id=rotation_id,
    )
