"""MinerService: transport-agnostic challenge handling.

The HTTP layer only authenticates, parses and serializes; every decision
about analysis, limits and deadlines is made here so it is testable
without a server.
"""

from __future__ import annotations

import time
import threading
import uuid
from datetime import datetime, timezone

from tracewarden_core.models import MinerResponse, Verdict

from tracewarden_miner.analyzers import AnalysisResult, Analyzer
from tracewarden_miner.analyzers.base import AnalysisContext
from tracewarden_miner.deadline import remaining_budget_ms, run_with_deadline
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.pipeline import ValidatedChallenge, validate_challenge

PROTOCOL_VERSION = "1.0.0"


class MinerService:
    def __init__(
        self,
        miner_hotkey: str,
        analyzer: Analyzer,
        *,
        limits: ResourceLimits | None = None,
    ) -> None:
        if not miner_hotkey:
            raise ValueError("miner_hotkey is required")
        self._hotkey = miner_hotkey
        self._analyzer = analyzer
        self._limits = limits or ResourceLimits()
        self._analysis_slots = threading.BoundedSemaphore(
            self._limits.max_concurrent_analyses
        )

    @property
    def hotkey(self) -> str:
        return self._hotkey

    @property
    def analyzer(self) -> Analyzer:
        return self._analyzer

    @property
    def limits(self) -> ResourceLimits:
        return self._limits

    def handle_challenge(self, payload: dict[str, object]) -> MinerResponse:
        """Validate, analyze under deadline, return a versioned MinerResponse."""
        started = time.monotonic()
        validated: ValidatedChallenge = validate_challenge(payload, self._limits)
        challenge = validated.challenge

        budget_ms = remaining_budget_ms(challenge.deadline_ms, (time.monotonic() - started) * 1000)
        context = AnalysisContext(
            challenge_id=challenge.challenge_id,
            benchmark_version=challenge.benchmark_version,
            analysis_profile=challenge.analysis_profile,
            deadline_ms=challenge.deadline_ms,
            timeout_seconds=max(0.0, budget_ms / 1000),
        )

        analyzer = self._analyzer
        trace = validated.trace

        def _run(_remaining: float) -> AnalysisResult:
            return analyzer.analyze(trace, context)

        result = run_with_deadline(
            _run, context.timeout_seconds, capacity=self._analysis_slots
        )

        notes = result.notes
        findings = result.findings
        if len(findings) > self._limits.max_findings:
            findings = findings[: self._limits.max_findings]
            notes = f"{notes} (truncated to {self._limits.max_findings} findings)"

        latency_ms = max(0, int((time.monotonic() - started) * 1000))
        return MinerResponse(
            response_id=f"resp-{uuid.uuid4().hex[:24]}",
            challenge_id=challenge.challenge_id,
            protocol_version=PROTOCOL_VERSION,
            miner_hotkey=self._hotkey,
            responded_at=datetime.now(timezone.utc),
            latency_ms=latency_ms,
            verdict=Verdict(result.verdict),
            overall_confidence=result.confidence,
            findings=findings,
            notes=notes,
        )
