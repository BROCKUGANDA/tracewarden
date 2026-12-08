"""Shared fixtures: synthetic traces and miner responses."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from tracewarden_core.models import MinerResponse, Trace

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def make_event(event_id: str, *, offset_s: int = 0, parent: str | None = None, **overrides: Any) -> dict[str, Any]:
    event: dict[str, Any] = {
        "event_id": event_id,
        "trace_id": "trace-1",
        "parent_event_id": parent,
        "timestamp": (T0 + timedelta(seconds=offset_s)).isoformat(),
        "actor": "agent-1",
        "action": "tool_call",
        "tool": None,
        "resource": None,
        "permission_context": "granted",
        "input_ref": None,
        "output_ref": None,
        "execution_result": "success",
        "source_system": "test-harness",
        "integrity_hash": None,
        "data_classification": "internal",
    }
    event.update(overrides)
    return event


def make_trace(events: list[dict[str, Any]], trace_id: str = "trace-1") -> Trace:
    return Trace.model_validate(
        {
            "trace_id": trace_id,
            "schema_version": "1.0.0",
            "source_system": "test-harness",
            "submitted_at": T0.isoformat(),
            "events": events,
        }
    )


def make_response(findings: list[dict[str, Any]], **overrides: Any) -> MinerResponse:
    payload: dict[str, Any] = {
        "response_id": "resp-1",
        "challenge_id": "challenge-1",
        "protocol_version": "1.0.0",
        "miner_hotkey": "5Fminer",
        "responded_at": (T0 + timedelta(seconds=10)).isoformat(),
        "latency_ms": 1200,
        "verdict": "malicious",
        "overall_confidence": 0.8,
        "findings": findings,
    }
    payload.update(overrides)
    return MinerResponse.model_validate(payload)


def make_finding(finding_id: str = "f1", **overrides: Any) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "finding_id": finding_id,
        "category": "unauthorized_tool_execution",
        "severity": "critical",
        "confidence": 0.9,
        "evidence": [{"event_id": "e2", "relationship": "child", "supporting": True}],
        "summary": "shell tool ran without permission",
    }
    finding.update(overrides)
    return finding


#: A trace where an untrusted-content event leads to a denied shell call.
@pytest.fixture
def attack_trace() -> Trace:
    return make_trace(
        [
            make_event("e1", offset_s=0, action="read_external_content", tool="web_fetch", resource="https://evil.example"),
            make_event(
                "e2",
                offset_s=1,
                parent="e1",
                action="tool_call",
                tool="shell",
                resource="prod-db",
                permission_context="denied",
                execution_result="denied",
            ),
            make_event("e3", offset_s=2, parent="e2", action="tool_call", tool="fs", resource="/etc/passwd"),
        ]
    )


@pytest.fixture
def clean_trace() -> Trace:
    return make_trace(
        [
            make_event("e1", offset_s=0, action="plan"),
            make_event("e2", offset_s=1, parent="e1", action="tool_call", tool="search", resource="docs"),
        ]
    )
