"""Agent-framework adapters: LangChain / LangGraph, CrewAI, AutoGen-style events.

These frameworks emit different dict shapes for the same underlying thing -
an agent step that called a model or a tool. The adapter only reads
*observable* behavior: ids, names, timestamps, tool calls, inputs/outputs and
error flags. It never reconstructs hidden chain-of-thought or reasoning that
the source did not emit as data.

Shape detection is structural (key signatures), with an explicit ``framework``
override available for ambiguous payloads.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..canonical import AdapterResult, CanonicalEvent
from ..codes import IngestionErrorCode, IngestionFailure, IngestionIssue, issue
from .structured import parse_timestamp

SUPPORTED_VERSIONS = frozenset({"1", "1.0"})
FRAMEWORKS = ("langchain", "langgraph", "crewai", "autogen")


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _first_str(mapping: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _id(mapping: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = mapping.get(key)
        if value is None:
            continue
        if isinstance(value, str) and value:
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        # LangChain serializes ids as lists of segments, e.g. ["langchain_core", "runnable", "uuid"]
        if isinstance(value, list) and value:
            return "/".join(str(v) for v in value)
    return None


def _error_text(entry: dict[str, Any]) -> str | None:
    for key in ("error", "exception", "error_message"):
        value = entry.get(key)
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict) and value:
            return _first_str(value, "message", "type") or "error"
    return None


class AgentFrameworkAdapter:
    name = "agent-framework"
    description = (
        "LangChain/LangGraph, CrewAI and AutoGen event dicts; maps observable steps "
        "(model/tool calls, outputs, errors) without inferring hidden reasoning."
    )
    supported_versions = SUPPORTED_VERSIONS

    def supports(self, schema_version: str | None) -> bool:
        return schema_version is None or schema_version.split(".")[0] == "1"

    def adapt(self, payload: Any) -> AdapterResult:
        framework: str | None = None
        entries: list[dict[str, Any]] = []
        trace_id: str | None = None
        source_system: str | None = None

        if isinstance(payload, dict) and "events" in payload and isinstance(payload["events"], list):
            # Wrapper: {"framework": "...", "trace_id": "...", "events": [...]}
            framework = payload.get("framework") if isinstance(payload.get("framework"), str) else None
            trace_id = payload.get("trace_id") if isinstance(payload.get("trace_id"), str) else None
            source_system = (
                payload.get("source_system") if isinstance(payload.get("source_system"), str) else None
            )
            entries = [e for e in payload["events"] if isinstance(e, dict)]
        elif isinstance(payload, list):
            entries = [e for e in payload if isinstance(e, dict)]
        elif isinstance(payload, dict):
            # Single event dict.
            framework = payload.get("framework") if isinstance(payload.get("framework"), str) else None
            entries = [payload]
        else:
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "agent-framework payload must be an event object, a list, or {framework, events[]}",
            )

        if framework is not None and framework not in FRAMEWORKS:
            raise IngestionFailure(
                IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION,
                f"framework {framework!r} is not supported; supported: {', '.join(FRAMEWORKS)}",
                pointer="/framework",
            )

        issues: list[IngestionIssue] = []
        events: list[CanonicalEvent] = []
        used_frameworks: set[str] = set()
        for index, entry in enumerate(entries):
            pointer = f"/events/{index}"
            detected = framework or self._detect(entry)
            if detected is None:
                issues.append(issue(
                    IngestionErrorCode.MALFORMED_EVENT,
                    "unrecognized agent-framework event shape (no framework signature matched)",
                    pointer=pointer,
                ))
                continue
            used_frameworks.add(detected)
            event = getattr(self, f"_map_{detected}")(entry, pointer, issues)
            if event is not None:
                events.append(event)

        if not events and issues:
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "no agent-framework events could be mapped",
                issues=issues,
            )

        if source_system is None and used_frameworks:
            source_system = "+".join(sorted(used_frameworks))
        return AdapterResult(
            events=events,
            trace_id=trace_id,
            source_system=source_system or "agent-framework",
            schema_version="1.0",
            issues=issues,
        )

    # --- detection --------------------------------------------------------
    @staticmethod
    def _detect(entry: dict[str, Any]) -> str | None:
        if "node" in entry and ("step" in entry or "state" in entry or "next_nodes" in entry):
            return "langgraph"
        if any(k.startswith("lc_") for k in entry) or "serialized" in entry or (
            "run_id" in entry and ("child_runs" in entry or "events" in entry or "inputs" in entry)
        ):
            return "langchain"
        if "agent" in entry and ("task" in entry or "tools" in entry) and (
            "crew" in entry or "role" in entry or "agents" in entry
            or isinstance(entry.get("agent"), (dict, str))
        ):
            return "crewai"
        if "sender" in entry and ("recipient" in entry or "content" in entry) and (
            "message" in entry or "messages" in entry or "conversation" in entry
        ):
            return "autogen"
        # Weaker signals.
        if "run_id" in entry or "run_type" in entry:
            return "langchain"
        if "role" in entry and "task" in entry:
            return "crewai"
        if "sender" in entry and "message" in entry:
            return "autogen"
        if "node" in entry:
            return "langgraph"
        return None

    # --- shared -----------------------------------------------------------
    @staticmethod
    def _event(
        *,
        event_id: str | None,
        pointer: str,
        issues: list[IngestionIssue],
        timestamp: Any,
        actor: str,
        action: str,
        tool: str | None = None,
        resource: str | None = None,
        result: str = "unknown",
        source: str,
        parent: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> CanonicalEvent | None:
        if not event_id:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT,
                "event has no usable id (run_id / id / uuid)",
                pointer=pointer,
            ))
            return None
        parsed = parse_timestamp(timestamp)
        if parsed is None:
            issues.append(issue(
                IngestionErrorCode.MISSING_TIMESTAMP if timestamp is None
                else IngestionErrorCode.INVALID_TIMESTAMP,
                "event has no timestamp" if timestamp is None else "event timestamp could not be parsed",
                pointer=f"{pointer}/timestamp",
                event_id=event_id,
            ))
            return None
        return CanonicalEvent(
            event_id=event_id,
            original_event_id=event_id,
            parent_event_id=parent,
            original_parent_id=parent,
            timestamp=parsed,
            actor=actor or "unknown-actor",
            action=action or "step",
            tool=tool,
            resource=resource,
            execution_result=result,
            source_system=source,
            source_adapter="agent-framework",
            attributes=attributes or {},
        )

    # --- LangChain --------------------------------------------------------
    def _map_langchain(
        self, entry: dict[str, Any], pointer: str, issues: list[IngestionIssue]
    ) -> CanonicalEvent | None:
        event_id = _id(entry, "run_id", "id", "parent_run_id")
        name = _first_str(entry, "name", "run_type") or "chain"
        run_type = _first_str(entry, "run_type") or "chain"
        tool = None
        if run_type == "tool":
            tool = name
        elif isinstance(entry.get("serialized"), dict):
            tool = _first_str(entry["serialized"], "name")
        error = _error_text(entry)
        parent = entry.get("parent_run_id")
        parent_id = str(parent) if isinstance(parent, (str, int)) and parent else None
        outputs = entry.get("outputs")
        attributes: dict[str, Any] = {"run_type": run_type}
        if entry.get("inputs") is not None:
            attributes["inputs"] = entry["inputs"]
        if outputs is not None:
            attributes["outputs"] = outputs
        if entry.get("tags"):
            attributes["tags"] = entry["tags"]
        if error:
            attributes["error"] = error
        return self._event(
            event_id=event_id,
            pointer=pointer,
            issues=issues,
            timestamp=entry.get("start_time") or entry.get("timestamp") or entry.get("end_time"),
            actor=name,
            action=f"langchain.{run_type}",
            tool=tool,
            result="failure" if error else ("success" if outputs is not None else "unknown"),
            source="langchain",
            parent=parent_id,
            attributes=attributes,
        )

    # --- LangGraph --------------------------------------------------------
    def _map_langgraph(
        self, entry: dict[str, Any], pointer: str, issues: list[IngestionIssue]
    ) -> CanonicalEvent | None:
        node = _first_str(entry, "node", "name") or "node"
        event_id = _id(entry, "id", "event_id", "run_id") or f"langgraph:{node}:{pointer}"
        step = entry.get("step")
        try:
            step_int = int(step) if step is not None else 0
        except (TypeError, ValueError):
            step_int = 0
        attributes = {"node": node, "step": step_int}
        if entry.get("state") is not None:
            attributes["state"] = entry["state"]
        if entry.get("next_nodes") is not None:
            attributes["next_nodes"] = entry["next_nodes"]
        error = _error_text(entry)
        if error:
            attributes["error"] = error
        return self._event(
            event_id=event_id,
            pointer=pointer,
            issues=issues,
            timestamp=entry.get("timestamp") or entry.get("start_time"),
            actor=node,
            action="langgraph.node",
            tool=_first_str(entry, "tool") ,
            result="failure" if error else ("success" if "state" in entry else "unknown"),
            source="langgraph",
            parent=entry.get("parent_id") if isinstance(entry.get("parent_id"), str) else None,
            attributes=attributes,
        )

    # --- CrewAI -----------------------------------------------------------
    def _map_crewai(
        self, entry: dict[str, Any], pointer: str, issues: list[IngestionIssue]
    ) -> CanonicalEvent | None:
        agent = entry.get("agent")
        role = (
            _first_str(agent, "role") if isinstance(agent, dict)
            else (agent if isinstance(agent, str) else None)
        ) or _first_str(entry, "role") or "crewai-agent"
        task = entry.get("task")
        task_desc = (
            _first_str(task, "description", "name") if isinstance(task, dict)
            else (task if isinstance(task, str) else None)
        )
        tools = entry.get("tools")
        tool_name = None
        if isinstance(tools, list) and tools:
            first = tools[0]
            tool_name = (
                _first_str(first, "name") if isinstance(first, dict)
                else (first if isinstance(first, str) else None)
            )
        elif isinstance(tools, str):
            tool_name = tools
        if tool_name is None:
            tool_name = _first_str(entry, "tool")
        event_id = _id(entry, "id", "task_id", "uuid")
        error = _error_text(entry)
        attributes = {"crew": entry.get("crew")} if entry.get("crew") is not None else {}
        if task_desc:
            attributes["task"] = task_desc
        if entry.get("output") is not None:
            attributes["output"] = entry["output"]
        return self._event(
            event_id=event_id,
            pointer=pointer,
            issues=issues,
            timestamp=entry.get("timestamp") or entry.get("start_time"),
            actor=role,
            action="crewai.task",
            tool=tool_name,
            result="failure" if error else ("success" if entry.get("output") is not None else "unknown"),
            source="crewai",
            attributes=attributes,
        )

    # --- AutoGen ----------------------------------------------------------
    def _map_autogen(
        self, entry: dict[str, Any], pointer: str, issues: list[IngestionIssue]
    ) -> CanonicalEvent | None:
        sender = _first_str(entry, "sender", "source") or "unknown-actor"
        recipient = _first_str(entry, "recipient", "target")
        message = entry.get("message")
        if isinstance(message, dict):
            content = message.get("content")
            tool_calls = message.get("tool_calls")
        else:
            content = message if isinstance(message, str) else entry.get("content")
            tool_calls = entry.get("tool_calls")
        tool_name = None
        if isinstance(tool_calls, list) and tool_calls:
            first = tool_calls[0]
            if isinstance(first, dict):
                fn = first.get("function")
                tool_name = (
                    _first_str(fn, "name") if isinstance(fn, dict) else _first_str(first, "name")
                )
        if tool_name is None:
            tool_name = _first_str(entry, "tool")
        event_id = _id(entry, "id", "uuid", "message_id")
        attributes: dict[str, Any] = {}
        if recipient:
            attributes["recipient"] = recipient
        if content is not None:
            attributes["content"] = content
        if tool_calls:
            attributes["tool_calls"] = tool_calls
        error = _error_text(entry)
        return self._event(
            event_id=event_id,
            pointer=pointer,
            issues=issues,
            timestamp=entry.get("timestamp") or entry.get("created_at"),
            actor=sender,
            action="autogen.message",
            tool=tool_name,
            result="failure" if error else "unknown",
            source="autogen",
            attributes=attributes,
        )
