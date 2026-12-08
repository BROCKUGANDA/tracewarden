"""Tool-call and permission/policy event adapter (MCP-style).

Accepts Model Context Protocol-ish JSON-RPC messages and policy decisions:

- ``{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search",
  "arguments": {...}}}`` -> tool call event
- ``{"jsonrpc": "2.0", "id": 1, "result": {...}}`` -> tool result event linked to the call
- ``{"type": "permission", "decision": "deny", "tool": "shell", "scope": "..."}``
  or ``{"method": "permissions/decide", "params": {...}}`` -> policy event
- ``{"type": "policy", "policy": "no-prod-writes", "result": "denied", ...}``

Denied tool invocations map to ``execution_result="denied"`` so downstream
analysis can distinguish refusal from failure.
"""

from __future__ import annotations

from typing import Any

from ..canonical import AdapterResult, CanonicalEvent
from ..codes import IngestionErrorCode, IngestionFailure, IngestionIssue, issue
from .structured import parse_timestamp

SUPPORTED_VERSIONS = frozenset({"1", "1.0", "2", "2.0"})  # MCP protocol versions

_DECISION_TO_RESULT = {
    "allow": "success",
    "allowed": "success",
    "permit": "success",
    "deny": "denied",
    "denied": "denied",
    "block": "denied",
    "blocked": "denied",
    "ask": "partial",
    "approval_required": "partial",
}


class ToolPermissionAdapter:
    name = "tool-permission"
    description = (
        "MCP/JSON-RPC tool calls and results plus permission/policy decisions "
        "(allow/deny/ask) mapped to canonical events with execution_result."
    )
    supported_versions = SUPPORTED_VERSIONS

    def supports(self, schema_version: str | None) -> bool:
        return schema_version is None or schema_version.split(".")[0] in {"1", "2"}

    def adapt(self, payload: Any) -> AdapterResult:
        if isinstance(payload, dict) and isinstance(payload.get("messages"), list):
            entries = [e for e in payload["messages"] if isinstance(e, dict)]
        elif isinstance(payload, list):
            entries = [e for e in payload if isinstance(e, dict)]
        elif isinstance(payload, dict):
            entries = [payload]
        else:
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "tool-permission payload must be an object, a list, or {messages[]}",
            )

        issues: list[IngestionIssue] = []
        events: list[CanonicalEvent] = []
        # Track calls so results can be parented to them.
        call_ids: dict[str, str] = {}
        for index, entry in enumerate(entries):
            pointer = f"/{index}" if isinstance(payload, (list, dict)) and "messages" in (
                payload if isinstance(payload, dict) else {}
            ) else ("/messages/" + str(index) if isinstance(payload, dict) and "messages" in payload else f"/{index}")
            event = self._map_entry(entry, pointer, issues, call_ids)
            if event is not None:
                events.append(event)

        if not events and issues:
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "no tool/permission events could be mapped",
                issues=issues,
            )
        return AdapterResult(
            events=events, source_system="mcp", schema_version="1.0", issues=issues
        )

    def _map_entry(
        self,
        entry: dict[str, Any],
        pointer: str,
        issues: list[IngestionIssue],
        call_ids: dict[str, str],
    ) -> CanonicalEvent | None:
        entry_type = entry.get("type")
        method = entry.get("method")
        raw_params = entry.get("params")
        params = raw_params if isinstance(raw_params, dict) else {}

        timestamp = parse_timestamp(entry.get("timestamp"))
        if timestamp is None:
            issues.append(issue(
                IngestionErrorCode.MISSING_TIMESTAMP if entry.get("timestamp") is None
                else IngestionErrorCode.INVALID_TIMESTAMP,
                "event has no usable timestamp",
                pointer=f"{pointer}/timestamp",
            ))
            return None

        rpc_id = entry.get("id")
        rpc_id_str = str(rpc_id) if isinstance(rpc_id, (str, int)) and not isinstance(rpc_id, bool) else None

        # Permission / policy decision.
        if entry_type in {"permission", "policy", "permission_decision"} or (
            isinstance(method, str) and method.startswith(("permissions/", "policy/"))
        ):
            decision = (
                entry.get("decision")
                or entry.get("result")
                or params.get("decision")
                or params.get("result")
            )
            decision_str = str(decision).lower() if decision is not None else "unknown"
            tool = (
                entry.get("tool") or params.get("tool") or params.get("resource")
                or entry.get("resource")
            )
            scope = entry.get("scope") or params.get("scope")
            policy = entry.get("policy") or params.get("policy")
            event_id = rpc_id_str or f"perm-{pointer.strip('/') or '0'}"
            if entry.get("event_id"):
                event_id = str(entry["event_id"])
            attributes = {"decision": decision_str}
            if policy:
                attributes["policy"] = policy
            if scope:
                attributes["scope"] = scope
            if entry.get("reason"):
                attributes["reason"] = entry["reason"]
            return CanonicalEvent(
                event_id=event_id,
                original_event_id=event_id,
                timestamp=timestamp,
                actor=str(entry.get("actor") or params.get("actor") or "policy-engine"),
                action=f"policy.{entry_type or 'decision'}",
                tool=tool if isinstance(tool, str) else None,
                permission_context=(
                    f"decision={decision_str}"
                    + (f"; policy={policy}" if policy else "")
                    + (f"; scope={scope}" if scope else "")
                ),
                execution_result=_DECISION_TO_RESULT.get(decision_str, "unknown"),
                source_system="mcp",
                source_adapter=self.name,
                attributes=attributes,
            )

        # Tool call.
        if method == "tools/call" or entry_type in {"tool_call", "tool"}:
            tool = params.get("name") or entry.get("tool") or entry.get("name")
            if not isinstance(tool, str) or not tool:
                issues.append(issue(
                    IngestionErrorCode.MALFORMED_EVENT,
                    "tool call has no tool name",
                    pointer=f"{pointer}/params/name",
                ))
                return None
            event_id = rpc_id_str or f"tool-{pointer.strip('/') or '0'}"
            call_ids[event_id] = event_id
            arguments = params.get("arguments") if params.get("arguments") is not None else entry.get("arguments")
            return CanonicalEvent(
                event_id=event_id,
                original_event_id=event_id,
                timestamp=timestamp,
                actor=str(entry.get("actor") or "agent"),
                action="tool.call",
                tool=tool,
                resource=params.get("resource") if isinstance(params.get("resource"), str) else None,
                permission_context=(
                    params.get("permission") if isinstance(params.get("permission"), str) else None
                ),
                execution_result="unknown",
                source_system="mcp",
                source_adapter=self.name,
                attributes={"arguments": arguments} if arguments is not None else {},
            )

        # Tool result.
        if "result" in entry or entry_type in {"tool_result", "result"}:
            result = entry.get("result")
            is_error = bool(entry.get("isError") or entry.get("is_error") or (
                isinstance(result, dict) and result.get("isError")
            ))
            parent = call_ids.get(rpc_id_str) if rpc_id_str else None
            event_id = (rpc_id_str + ":result") if rpc_id_str else f"result-{pointer.strip('/') or '0'}"
            attributes = {}
            if result is not None:
                attributes["result"] = result
            if entry.get("error") is not None:
                attributes["error"] = entry["error"]
            return CanonicalEvent(
                event_id=event_id,
                original_event_id=event_id,
                parent_event_id=parent,
                original_parent_id=parent,
                timestamp=timestamp,
                actor=str(entry.get("actor") or "agent"),
                action="tool.result",
                execution_result="failure" if (is_error or entry.get("error") is not None) else "success",
                source_system="mcp",
                source_adapter=self.name,
                attributes=attributes,
            )

        # Policy evaluation record with explicit result.
        if entry_type in {"tool_denied", "tool_blocked"}:
            event_id = rpc_id_str or f"denied-{pointer.strip('/') or '0'}"
            tool = entry.get("tool") if isinstance(entry.get("tool"), str) else None
            return CanonicalEvent(
                event_id=event_id,
                original_event_id=event_id,
                timestamp=timestamp,
                actor=str(entry.get("actor") or "policy-engine"),
                action=f"tool.{entry_type.split('_', 1)[-1]}",
                tool=tool,
                permission_context=str(entry.get("reason")) if entry.get("reason") else None,
                execution_result="denied",
                source_system="mcp",
                source_adapter=self.name,
                attributes={"reason": entry.get("reason")} if entry.get("reason") else {},
            )

        issues.append(issue(
            IngestionErrorCode.MALFORMED_EVENT,
            "unrecognized tool/permission entry (need tools/call, result, or a decision)",
            pointer=pointer,
        ))
        return None
