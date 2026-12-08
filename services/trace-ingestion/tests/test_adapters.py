"""Adapter mapping tests: each adapter, id mapping, rejection reports."""

from __future__ import annotations

import pytest

from tracewarden_ingestion.canonical import AdapterRegistry, default_registry
from tracewarden_ingestion.codes import IngestionErrorCode, IngestionFailure

from .conftest import event, structured_payload


# --- registry -------------------------------------------------------------

def test_default_registry_has_builtin_adapters():
    registry = default_registry()
    assert registry.names() == ["agent-framework", "otlp-json", "structured-json", "tool-permission"]
    described = {d["name"]: d for d in registry.describe()}
    assert "1.0" in described["structured-json"]["supported_versions"]


def test_unknown_adapter_is_cataloged():
    with pytest.raises(IngestionFailure) as info:
        default_registry().get("does-not-exist")
    assert info.value.code is IngestionErrorCode.UNKNOWN_ADAPTER
    assert "structured-json" in info.value.detail


def test_custom_adapter_entrypoint():
    class MyAdapter:
        name = "my-adapter"
        description = "custom"
        supported_versions = frozenset({"1"})

        def supports(self, schema_version):
            return True

        def adapt(self, payload):
            from tracewarden_ingestion.canonical import AdapterResult

            return AdapterResult(events=[])

    registry = AdapterRegistry()
    registry.register(MyAdapter())
    assert "my-adapter" in registry
    assert registry.get("my-adapter").name == "my-adapter"


# --- structured JSON ------------------------------------------------------

def test_structured_maps_all_fields(service):
    record, _ = service.submit(structured_payload(event(
        event_id="e1",
        parent_event_id=None,
        timestamp="2026-01-01T00:00:00Z",
        actor="planner",
        action="tool.call",
        tool="search",
        resource="docs",
        permission_context="scope=read",
        input_ref="blob://in",
        output_ref="blob://out",
        execution_result="success",
        data_classification="internal",
    )))
    [mapped] = record.result.events
    assert mapped.event_id == "e1"
    assert mapped.tool == "search"
    assert mapped.resource == "docs"
    assert mapped.permission_context == "scope=read"
    assert mapped.input_ref == "blob://in"
    assert mapped.output_ref == "blob://out"
    assert mapped.execution_result == "success"
    assert mapped.timestamp.isoformat().startswith("2026-01-01T00:00:00")


def test_structured_unsupported_schema_is_actionable(service):
    payload = structured_payload(event(), schema="tracewarden-events/9.9")
    with pytest.raises(IngestionFailure) as info:
        service.submit(payload)
    assert info.value.code is IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION
    assert "tracewarden-events/1.0" in info.value.detail
    assert info.value.pointer == "/schema"


def test_structured_precise_rejection_report(service):
    payload = structured_payload(
        event("e1"),
        {"event_id": "e2", "actor": "x", "action": "y"},             # missing timestamp
        {"event_id": "e3", "timestamp": "nope", "actor": "x", "action": "y"},  # bad timestamp
        {"timestamp": "2026-01-01T00:00:00Z", "actor": "x", "action": "y"},   # missing id
    )
    with pytest.raises(IngestionFailure) as info:
        service.submit(payload)
    problem = info.value.as_problem()
    pointers = {i["pointer"] for i in problem["issues"]}
    assert "/events/1/timestamp" in pointers
    assert "/events/2/timestamp" in pointers
    assert "/events/3/event_id" in pointers
    codes = {i["code"] for i in problem["issues"]}
    assert IngestionErrorCode.MISSING_TIMESTAMP.value in codes
    assert IngestionErrorCode.INVALID_TIMESTAMP.value in codes
    assert IngestionErrorCode.MALFORMED_EVENT.value in codes


def test_structured_partial_malformation_rejects_whole_trace(service):
    """Evidence integrity: a trace with unmappable events is rejected, not silently trimmed."""
    payload = structured_payload(
        event("e1"),
        {"event_id": "e2", "actor": "x", "action": "y"},  # no timestamp
    )
    with pytest.raises(IngestionFailure) as info:
        service.submit(payload)
    assert info.value.code is IngestionErrorCode.MISSING_TIMESTAMP
    problem = info.value.as_problem()
    assert problem["issues"][0]["pointer"] == "/events/1/timestamp"
    assert problem["issues"][0]["event_id"] == "e2"


def test_structured_epoch_timestamp(service):
    record, _ = service.submit(structured_payload(event(timestamp=1767225600)))
    assert record.result.events[0].timestamp.year == 2026


# --- OTLP -----------------------------------------------------------------

def _otlp_payload():
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [
                    {"key": "service.name", "value": {"stringValue": "agent-runtime"}},
                ]},
                "scopeSpans": [
                    {
                        "scope": {"name": "tracewarden.instrumentation"},
                        "spans": [
                            {
                                "traceId": "5b8efff798038103d269b633813fc60c",
                                "spanId": "eee19b7ec3c1b174",
                                "parentSpanId": "0000000000000000",
                                "name": "invoke_agent",
                                "kind": 1,
                                "startTimeUnixNano": "1700000000000000000",
                                "endTimeUnixNano": "1700000001500000000",
                                "attributes": [
                                    {"key": "gen_ai.tool.name", "value": {"stringValue": "search"}},
                                    {"key": "gen_ai.agent.name", "value": {"stringValue": "planner"}},
                                ],
                                "status": {"code": 1},
                            },
                            {
                                "traceId": "5b8efff798038103d269b633813fc60c",
                                "spanId": "aaa19b7ec3c1b175",
                                "parentSpanId": "eee19b7ec3c1b174",
                                "name": "tool_call",
                                "kind": 3,
                                "startTimeUnixNano": 1700000002000000000,
                                "endTimeUnixNano": 1700000003000000000,
                                "status": {"code": 2, "message": "boom"},
                                "events": [{"name": "exception", "attributes": []}],
                            },
                        ],
                    }
                ],
            }
        ]
    }


def test_otlp_maps_spans_losslessly(service):
    record, _ = service.submit(_otlp_payload(), adapter="otlp-json")
    events = {e.event_id: e for e in record.result.events}
    assert set(events) == {"eee19b7ec3c1b174", "aaa19b7ec3c1b175"}
    root = events["eee19b7ec3c1b174"]
    child = events["aaa19b7ec3c1b175"]
    assert root.parent_event_id is None  # all-zero parentSpanId is a root
    assert root.original_parent_id == "0000000000000000"
    assert child.parent_event_id == "eee19b7ec3c1b174"
    assert root.tool == "search"
    assert root.actor == "planner"
    assert root.execution_result == "success"
    assert child.execution_result == "failure"
    assert record.result.source_system == "opentelemetry/agent-runtime"
    # Mapping is recorded in the artifact.
    mapping = record.result.artifact["integrity"]["event_id_map"]
    assert mapping["aaa19b7ec3c1b175"]["original_parent_id"] == "eee19b7ec3c1b174"


def test_otlp_rejects_non_otlp_payload(service):
    with pytest.raises(IngestionFailure) as info:
        service.submit({"spans": []}, adapter="otlp-json")
    assert info.value.code is IngestionErrorCode.ADAPTER_ERROR


def test_otlp_span_missing_timestamp_reported(service):
    payload = _otlp_payload()
    span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][1]
    del span["startTimeUnixNano"], span["endTimeUnixNano"]
    with pytest.raises(IngestionFailure) as info:
        service.submit(payload, adapter="otlp-json")
    assert info.value.code is IngestionErrorCode.MISSING_TIMESTAMP
    assert info.value.issues[0].event_id == "aaa19b7ec3c1b175"


# --- agent frameworks -----------------------------------------------------

def test_langchain_event_mapping(service):
    payload = {
        "events": [
            {
                "run_id": "run-1",
                "parent_run_id": None,
                "run_type": "chain",
                "name": "AgentExecutor",
                "start_time": "2026-01-01T00:00:00Z",
                "inputs": {"question": "hi"},
                "outputs": {"answer": "hello"},
            },
            {
                "run_id": "run-2",
                "parent_run_id": "run-1",
                "run_type": "tool",
                "name": "search",
                "start_time": "2026-01-01T00:00:01Z",
                "inputs": {"query": "docs"},
            },
        ]
    }
    record, _ = service.submit(payload, adapter="agent-framework")
    events = {e.event_id: e for e in record.result.events}
    assert events["run-1"].action == "langchain.chain"
    assert events["run-1"].execution_result == "success"
    assert events["run-2"].tool == "search"
    assert events["run-2"].parent_event_id == "run-1"
    assert record.result.source_system == "langchain"


def test_langgraph_event_mapping(service):
    payload = {"events": [
        {"node": "planner", "step": 1, "timestamp": "2026-01-01T00:00:00Z", "id": "n1",
         "state": {"messages": []}, "next_nodes": ["tools"]},
        {"node": "tools", "step": 2, "timestamp": "2026-01-01T00:00:01Z", "id": "n2",
         "parent_id": "n1", "tool": "search"},
    ]}
    record, _ = service.submit(payload, adapter="agent-framework")
    [first, second] = record.result.events
    assert first.action == "langgraph.node"
    assert first.actor == "planner"
    assert second.parent_event_id == "n1"
    assert second.tool == "search"


def test_crewai_event_mapping(service):
    payload = {"events": [{
        "id": "task-1",
        "agent": {"role": "Researcher"},
        "task": {"description": "find docs"},
        "tools": [{"name": "web_search"}],
        "timestamp": "2026-01-01T00:00:00Z",
        "output": "found",
    }]}
    record, _ = service.submit(payload, adapter="agent-framework")
    [mapped] = record.result.events
    assert mapped.actor == "Researcher"
    assert mapped.tool == "web_search"
    assert mapped.action == "crewai.task"
    assert mapped.execution_result == "success"


def test_autogen_event_mapping(service):
    payload = {"events": [{
        "id": "m1",
        "sender": "assistant",
        "recipient": "user",
        "message": {"content": "calling tool", "tool_calls": [{"function": {"name": "calc"}}]},
        "timestamp": "2026-01-01T00:00:00Z",
    }]}
    record, _ = service.submit(payload, adapter="agent-framework")
    [mapped] = record.result.events
    assert mapped.actor == "assistant"
    assert mapped.tool == "calc"
    assert mapped.action == "autogen.message"


def test_agent_framework_never_invents_reasoning(service):
    """Only observable fields are mapped: no reasoning/thought is synthesized."""
    payload = {"events": [{
        "run_id": "r1", "run_type": "llm", "name": "ChatOpenAI",
        "start_time": "2026-01-01T00:00:00Z", "outputs": {"generations": []},
    }]}
    record, _ = service.submit(payload, adapter="agent-framework")
    [mapped] = record.result.events
    assert "reasoning" not in mapped.attributes
    assert "thought" not in mapped.attributes
    assert mapped.action == "langchain.llm"


def test_agent_framework_unsupported_framework(service):
    with pytest.raises(IngestionFailure) as info:
        service.submit({"framework": "unknown-fw", "events": []}, adapter="agent-framework")
    assert info.value.code is IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION


def test_agent_framework_unrecognized_event(service):
    with pytest.raises(IngestionFailure) as info:
        service.submit({"events": [{"foo": "bar"}]}, adapter="agent-framework")
    assert info.value.code is IngestionErrorCode.ADAPTER_ERROR
    assert info.value.issues[0].pointer == "/events/0"


# --- tool / permission ----------------------------------------------------

def test_tool_call_result_and_denial(service):
    payload = {"messages": [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "shell", "arguments": {"cmd": "ls"}},
         "timestamp": "2026-01-01T00:00:00Z"},
        {"jsonrpc": "2.0", "id": 1, "result": {"content": "ok"},
         "timestamp": "2026-01-01T00:00:01Z"},
        {"type": "permission", "decision": "deny", "tool": "shell",
         "policy": "no-prod-writes", "scope": "prod",
         "timestamp": "2026-01-01T00:00:02Z", "id": "p1"},
    ]}
    record, _ = service.submit(payload, adapter="tool-permission")
    events = {e.event_id: e for e in record.result.events}
    assert events["1"].action == "tool.call"
    assert events["1"].tool == "shell"
    assert events["1:result"].parent_event_id == "1"
    assert events["1:result"].execution_result == "success"
    assert events["p1"].execution_result == "denied"
    assert "policy=no-prod-writes" in events["p1"].permission_context


def test_tool_permission_missing_timestamp(service):
    with pytest.raises(IngestionFailure) as info:
        service.submit({"messages": [{"jsonrpc": "2.0", "method": "tools/call",
                                      "params": {"name": "x"}}]},
                       adapter="tool-permission")
    assert info.value.code is IngestionErrorCode.ADAPTER_ERROR
    assert info.value.issues[0].code is IngestionErrorCode.MISSING_TIMESTAMP
