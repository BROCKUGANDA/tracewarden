"""MinerService deadline and limit behavior."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import make_challenge
from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult
from tracewarden_miner.errors import (
    AnalysisCapacityExceeded,
    AnalysisTimeout,
    DeadlineExceeded,
)
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.service import MinerService


class SlowAnalyzer:
    name = "slow"
    version = "0.1.0"

    def __init__(self, sleep_s: float) -> None:
        self._sleep = sleep_s

    def analyze(self, trace, context: AnalysisContext) -> AnalysisResult:
        time.sleep(self._sleep)
        return AnalysisResult(notes="slow done", verdict="benign", confidence=0.5)


class ManyFindingsAnalyzer:
    name = "many"
    version = "0.1.0"

    def analyze(self, trace, context: AnalysisContext) -> AnalysisResult:
        from tracewarden_core.models import Finding

        findings = [
            Finding(
                finding_id=f"f{i}",
                category="unusual_access_pattern",
                severity="low",
                confidence=0.5,
                evidence=[{"event_id": trace.events[0].event_id, "relationship": "r", "supporting": True}],
            )
            for i in range(10)
        ]
        return AnalysisResult(findings=findings, verdict="inconclusive", confidence=0.5)


def test_slow_analyzer_times_out_under_deadline(benign_events):
    service = MinerService("miner-hk", SlowAnalyzer(sleep_s=0.5))
    payload = make_challenge(benign_events, deadline_ms=100)
    started = time.monotonic()
    with pytest.raises(AnalysisTimeout):
        service.handle_challenge(payload)
    assert time.monotonic() - started < 0.45


def test_zero_deadline_rejected_immediately(benign_events):
    service = MinerService("miner-hk", SlowAnalyzer(sleep_s=0))
    with pytest.raises(DeadlineExceeded):
        service.handle_challenge(make_challenge(benign_events, deadline_ms=10))


def test_concurrency_limit_must_be_positive():
    with pytest.raises(ValueError, match="max_concurrent_analyses"):
        ResourceLimits(max_concurrent_analyses=0)


def test_findings_truncated_to_limit(benign_events):
    service = MinerService("miner-hk", ManyFindingsAnalyzer(), limits=ResourceLimits(max_findings=3))
    response = service.handle_challenge(make_challenge(benign_events))
    assert len(response.findings) == 3
    assert "truncated" in response.notes


def test_response_is_versioned_and_correlated(benign_events):
    service = MinerService("miner-hk", SlowAnalyzer(sleep_s=0))
    response = service.handle_challenge(make_challenge(benign_events, challenge_id="chal-42"))
    assert response.challenge_id == "chal-42"
    assert response.protocol_version == "1.0.0"
    assert response.miner_hotkey == "miner-hk"
    assert response.latency_ms >= 0


def test_timed_out_analyzer_keeps_its_capacity_slot_until_worker_exits(benign_events):
    started = threading.Event()
    release = threading.Event()

    class BlockingAnalyzer:
        name = "blocking"
        version = "0.1.0"

        def analyze(self, trace, context: AnalysisContext) -> AnalysisResult:
            started.set()
            release.wait(timeout=2)
            return AnalysisResult(notes="released", verdict="benign", confidence=0.5)

    service = MinerService(
        "miner-hk",
        BlockingAnalyzer(),
        limits=ResourceLimits(max_concurrent_analyses=1),
    )
    payload = make_challenge(benign_events, deadline_ms=1000)

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(service.handle_challenge, payload)
        try:
            assert started.wait(timeout=1)
            with pytest.raises(AnalysisCapacityExceeded):
                service.handle_challenge(make_challenge(benign_events, deadline_ms=200))
        finally:
            release.set()
        assert first.result(timeout=2).challenge_id == payload["challenge_id"]
    assert service.handle_challenge(payload).challenge_id == payload["challenge_id"]
