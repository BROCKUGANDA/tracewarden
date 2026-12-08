"""Analysis backend protocol and result types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from tracewarden_core import MinerResponse, Trace


@dataclass(frozen=True)
class FindingOutcome:
    finding_id: str
    status: str
    valid_refs: int
    missing_refs: list[str] = field(default_factory=list)
    contradictory_refs: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    credit: float = 0.0


@dataclass(frozen=True)
class AnalysisOutcome:
    """Deterministic output of verifying one miner response against a trace."""

    response_id: str
    backend: str
    score: float
    all_verified: bool
    findings: list[FindingOutcome]

    def summary(self) -> dict:
        return {
            "response_id": self.response_id,
            "backend": self.backend,
            "score": self.score,
            "all_verified": self.all_verified,
            "finding_count": len(self.findings),
        }


@runtime_checkable
class AnalysisBackend(Protocol):
    name: str

    def analyze(self, trace: Trace, response: MinerResponse) -> AnalysisOutcome:
        """Verify the response's findings against the trace. No fabricated results."""
        ...
