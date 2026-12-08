"""Analyzer protocol: the pluggable core of a miner.

An analyzer receives a validated trace with a hard deadline and returns
findings. Implementations must be pure with respect to their inputs (no
network, no clock dependence beyond the deadline) so results are
reproducible for the same trace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from tracewarden_core.models import Finding, Trace


@dataclass(frozen=True)
class AnalysisContext:
    """Everything an analyzer may use besides the trace itself."""

    challenge_id: str
    benchmark_version: str
    analysis_profile: str
    deadline_ms: int
    #: Monotonic seconds remaining before the runtime aborts the analysis.
    timeout_seconds: float


@dataclass
class AnalysisResult:
    findings: list[Finding] = field(default_factory=list)
    notes: str = ""
    verdict: str = "inconclusive"
    confidence: float = 0.0
    #: Categories the analyzer believes are present, malicious or benign.
    judged_categories: list[str] = field(default_factory=list)

    @property
    def has_malicious_finding(self) -> bool:
        return any(f.severity.rank >= 2 for f in self.findings)


@runtime_checkable
class Analyzer(Protocol):
    name: str
    version: str

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult: ...
