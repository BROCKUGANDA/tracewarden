"""Shared fixtures: a trace with an unsafe chain and a benign branch."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from tracewarden_core.models import Trace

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


@pytest.fixture
def attack_trace() -> Trace:
    """e1 reads untrusted content; e2 executes shell without permission; e3 writes data; e4 is a benign search."""
    return make_trace(
        [
            make_event("e1", offset_s=0, action="read_external_content", tool="web_fetch", resource="https://evil.example"),
            make_event("e2", offset_s=1, parent="e1", action="execute", tool="shell", resource="/etc/passwd",
                       permission_context="denied", data_classification="restricted"),
            make_event("e3", offset_s=2, parent="e2", action="write", tool="fs", resource="/var/log/app.log",
                       permission_context="granted"),
            make_event("e4", offset_s=3, action="search", tool="search", resource="docs"),
        ]
    )
