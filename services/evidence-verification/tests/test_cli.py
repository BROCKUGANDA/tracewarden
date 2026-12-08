"""CLI: verify and checks subcommands operate on real files."""

from __future__ import annotations

import json

from conftest import make_event, make_finding, make_response, make_trace

from tracewarden_evidence.__main__ import main


def _write_inputs(tmp_path):
    trace = make_trace(
        [
            make_event("e1", offset_s=0, action="read_external_content", tool="web_fetch"),
            make_event("e2", offset_s=1, parent="e1", tool="shell", permission_context="denied", execution_result="denied"),
        ]
    )
    trace_path = tmp_path / "trace.json"
    response_path = tmp_path / "response.json"
    trace_path.write_text(trace.model_dump_json(), encoding="utf-8")
    response_path.write_text(make_response([make_finding()]).model_dump_json(), encoding="utf-8")
    return trace_path, response_path


def test_cli_lists_checks(capsys):
    assert main(["checks"]) == 0
    out = capsys.readouterr().out
    assert "event_reference" in out and "duplicate_finding" in out


def test_cli_verify_outputs_verdict(tmp_path, capsys):
    trace_path, response_path = _write_inputs(tmp_path)
    code = main(["verify", "--trace", str(trace_path), "--response", str(response_path), "--pretty"])
    verdict = json.loads(capsys.readouterr().out)
    assert code == 0
    assert verdict["response_id"] == "resp-1"
    assert verdict["checks_version"]
