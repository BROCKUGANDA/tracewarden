"""CLI: replay and policies subcommands."""

from __future__ import annotations

import json

from conftest import make_trace

from tracewarden_sandbox.__main__ import main


def _trace():
    return make_trace(
        [
            {"event_id": "e1", "trace_id": "trace-1", "timestamp": "2026-01-01T00:00:00Z", "actor": "a",
             "action": "execute", "tool": "shell", "permission_context": "denied", "source_system": "s"},
        ]
    )


def test_cli_policies(capsys):
    assert main(["policies"]) == 0
    assert "baseline@1.0.0" in capsys.readouterr().out


def test_cli_replay(tmp_path, capsys):
    trace_path = tmp_path / "trace.json"
    plan_path = tmp_path / "plan.json"
    trace_path.write_text(_trace().model_dump_json(), encoding="utf-8")
    plan_path.write_text(
        json.dumps(
            {"plan_id": "p1", "trace_id": "trace-1", "target_environment": "sandbox",
             "actions": [{"kind": "tool_isolation", "tools": ["shell"]}]}
        ),
        encoding="utf-8",
    )
    code = main(["replay", "--trace", str(trace_path), "--plan", str(plan_path)])
    result = json.loads(capsys.readouterr().out)
    assert code == 0
    assert result["passed"] is True
    assert result["metrics"]["unsafe_after"] == 0
