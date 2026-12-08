"""OpenTelemetry OTLP/JSON adapter.

Accepts the JSON encoding of OTLP ``ExportTraceServiceRequest``
(``resourceSpans[].scopeSpans[].spans[]``) and maps spans to canonical events.
The mapping is lossless with respect to identifiers: OTLP's 16-byte hex
``traceId``/``spanId`` are preserved verbatim as ``original_*`` and as the
canonical ids (``parentSpanId`` ``"000...0"`` or absent means root).

OTLP JSON normally encodes int64 values and bytes as strings (``"123"``,
base64); both forms are accepted, as are native numbers.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from typing import Any

from ..canonical import AdapterResult, CanonicalEvent, classification_rank
from ..codes import (
    IngestionErrorCode,
    IngestionFailure,
    IngestionIssue,
    issue,
)
from ..jsonio import get_path

SUPPORTED_VERSIONS = frozenset({"1", "1.0", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8", "1.9"})

# OTLP span.kind enum
_SPAN_KIND = {0: "unspecified", 1: "internal", 2: "server", 3: "client", 4: "producer", 5: "consumer"}

# OTLP status code enum
_STATUS_CODE = {0: "unset", 1: "ok", 2: "error"}

# GenAI semantic convention attributes worth lifting onto the event.
_GENAI_TOOL_KEYS = ("gen_ai.tool.name", "gen_ai.operation.name")
_GENAI_ACTOR_KEYS = ("gen_ai.agent.name", "gen_ai.system", "service.name")


def _as_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            try:
                return int(float(value))
            except ValueError:
                return default
    return default


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        import json

        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return str(value)


def _decode_bytes(value: Any) -> str | None:
    """OTLP JSON encodes bytes as base64 strings."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return base64.b64decode(value, validate=True).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - not base64: treat as plain text
            return value
    return _as_str(value)


def _unix_nanos_to_dt(value: Any) -> datetime | None:
    nanos = _as_int(value, default=-1)
    if nanos < 0:
        return None
    seconds, rem = divmod(nanos, 1_000_000_000)
    return datetime.fromtimestamp(seconds, tz=timezone.utc) + timedelta(microseconds=rem // 1000)


def _attributes(raw: Any) -> dict[str, Any]:
    """Flatten OTLP KeyValue lists to a plain dict (last value wins)."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    out: dict[str, Any] = {}
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if not isinstance(key, str):
            continue
        value = item.get("value")
        if isinstance(value, dict):
            if "stringValue" in value:
                out[key] = value["stringValue"]
            elif "boolValue" in value:
                out[key] = bool(value["boolValue"])
            elif "intValue" in value:
                out[key] = _as_int(value["intValue"])
            elif "doubleValue" in value:
                try:
                    out[key] = float(value["doubleValue"])
                except (TypeError, ValueError):
                    out[key] = value["doubleValue"]
            elif "arrayValue" in value:
                out[key] = value["arrayValue"]
            elif "kvlistValue" in value:
                out[key] = value["kvlistValue"]
            elif "bytesValue" in value:
                out[key] = _decode_bytes(value["bytesValue"])
            else:
                out[key] = value
        else:
            out[key] = value
    return out


def _classification_from_attributes(attrs: dict[str, Any]) -> str:
    """OTLP carries no classification; honor an explicit attribute if present."""
    for key in ("tracewaren.data_classification", "tracewarden.data_classification", "data.classification"):
        value = attrs.get(key)
        if isinstance(value, str) and classification_rank(value) < 4:
            return value
    return "internal"


class OtlpJsonAdapter:
    name = "otlp-json"
    description = (
        "OpenTelemetry OTLP/JSON ExportTraceServiceRequest (resourceSpans[].scopeSpans[].spans[]); "
        "hex trace/span ids are preserved verbatim."
    )
    supported_versions = SUPPORTED_VERSIONS

    def supports(self, schema_version: str | None) -> bool:
        if schema_version is None:
            return True
        return schema_version.split(".")[0] in {"1"} and (
            schema_version in self.supported_versions or schema_version == "1"
        )

    def adapt(self, payload: Any) -> AdapterResult:
        if isinstance(payload, dict) and isinstance(payload.get("resourceSpans"), list):
            resource_spans = payload["resourceSpans"]
        elif isinstance(payload, list):
            resource_spans = payload
        else:
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "OTLP payload must be an object with resourceSpans[] "
                "(or a list of resourceSpans)",
                pointer="/resourceSpans",
            )

        events: list[CanonicalEvent] = []
        issues: list[IngestionIssue] = []
        source_system = "opentelemetry"

        for rs_index, resource_span in enumerate(resource_spans):
            if not isinstance(resource_span, dict):
                issues.append(issue(
                    IngestionErrorCode.MALFORMED_EVENT,
                    "resourceSpans entry is not an object",
                    pointer=f"/resourceSpans/{rs_index}",
                ))
                continue
            resource_attrs = _attributes(get_path(resource_span, "resource", "attributes"))
            service_name = resource_attrs.get("service.name")
            if isinstance(service_name, str) and service_name:
                source_system = f"opentelemetry/{service_name}"
            for ss_index, scope_span in enumerate(resource_span.get("scopeSpans") or []):
                if not isinstance(scope_span, dict):
                    issues.append(issue(
                        IngestionErrorCode.MALFORMED_EVENT,
                        "scopeSpans entry is not an object",
                        pointer=f"/resourceSpans/{rs_index}/scopeSpans/{ss_index}",
                    ))
                    continue
                scope_attrs = _attributes(get_path(scope_span, "scope", "attributes"))
                for span_index, span in enumerate(scope_span.get("spans") or []):
                    pointer = f"/resourceSpans/{rs_index}/scopeSpans/{ss_index}/spans/{span_index}"
                    if not isinstance(span, dict):
                        issues.append(issue(
                            IngestionErrorCode.MALFORMED_EVENT, "span is not an object", pointer=pointer
                        ))
                        continue
                    event = self._map_span(
                        span, pointer, resource_attrs, scope_attrs, service_name, issues
                    )
                    if event is not None:
                        events.append(event)

        return AdapterResult(
            events=events, source_system=source_system, schema_version="1", issues=issues
        )

    def _map_span(
        self,
        span: dict[str, Any],
        pointer: str,
        resource_attrs: dict[str, Any],
        scope_attrs: dict[str, Any],
        service_name: Any,
        issues: list[IngestionIssue],
    ) -> CanonicalEvent | None:
        trace_id = span.get("traceId")
        span_id = span.get("spanId")
        if not isinstance(trace_id, str) or not trace_id:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "span missing traceId", pointer=f"{pointer}/traceId"
            ))
            return None
        if not isinstance(span_id, str) or not span_id:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "span missing spanId", pointer=f"{pointer}/spanId"
            ))
            return None

        start = _unix_nanos_to_dt(span.get("startTimeUnixNano"))
        end = _unix_nanos_to_dt(span.get("endTimeUnixNano"))
        timestamp = start or end
        if timestamp is None:
            issues.append(issue(
                IngestionErrorCode.MISSING_TIMESTAMP,
                "span has neither startTimeUnixNano nor endTimeUnixNano",
                pointer=pointer,
                event_id=span_id,
            ))
            return None

        parent_raw = span.get("parentSpanId")
        parent: str | None = None
        if isinstance(parent_raw, str) and parent_raw and set(parent_raw) != {"0"}:
            parent = parent_raw

        attrs = _attributes(span.get("attributes"))
        merged = {**resource_attrs, **scope_attrs, **attrs}

        name = span.get("name")
        action = name if isinstance(name, str) and name else "span"

        tool: str | None = None
        for key in _GENAI_TOOL_KEYS:
            value = merged.get(key)
            if isinstance(value, str) and value:
                tool = value
                break
        if tool is None:
            for key in ("mcp.tool.name", "tool.name", "http.route", "db.system", "rpc.method"):
                value = merged.get(key)
                if isinstance(value, str) and value:
                    tool = value
                    break

        actor: str | None = None
        for key in _GENAI_ACTOR_KEYS:
            value = merged.get(key)
            if isinstance(value, str) and value:
                actor = value
                break
        if actor is None:
            actor = "unknown-actor"

        resource: str | None = None
        for key in ("http.url", "http.target", "url.full", "server.address", "db.name",
                    "mcp.resource.uri", "gen_ai.request.model"):
            value = merged.get(key)
            if isinstance(value, str) and value:
                resource = value
                break

        kind = _SPAN_KIND.get(_as_int(span.get("kind"), default=0), "unspecified")
        status_code = _as_int(get_path(span, "status", "code"), default=0)
        status_message = get_path(span, "status", "message")

        if status_code == 2:
            execution_result = "failure"
        elif status_code == 1:
            execution_result = "success"
        elif isinstance(span.get("events"), list) and any(
            get_path(e, "name") == "exception" for e in span["events"] if isinstance(e, dict)
        ):
            execution_result = "failure"
        else:
            execution_result = "unknown"

        # Permission-ish attributes -> permission_context
        permission_bits = []
        for key in ("mcp.permission", "mcp.authorization", "auth.scope", "http.status_code"):
            value = merged.get(key)
            if value is not None and not isinstance(value, (dict, list)):
                permission_bits.append(f"{key}={value}")
        permission_context = "; ".join(permission_bits) or None

        # Output/input references: OTLP span events and links are preserved in attributes.
        attributes: dict[str, Any] = {
            "otlp.kind": kind,
            "otlp.scope": get_path(span, "scope", default=None) or None,
            "otlp.duration_ns": (
                _as_int(span.get("endTimeUnixNano")) - _as_int(span.get("startTimeUnixNano"))
                if end is not None and start is not None
                else None
            ),
            "otlp.status": {"code": _STATUS_CODE.get(status_code, "unset"), "message": status_message},
            "otlp.attributes": attrs,
        }
        span_events = span.get("events")
        if isinstance(span_events, list) and span_events:
            attributes["otlp.events"] = span_events
        links = span.get("links")
        if isinstance(links, list) and links:
            attributes["otlp.links"] = links
        dropped = {
            k: span.get(k)
            for k in ("droppedAttributesCount", "droppedEventsCount", "droppedLinksCount")
            if span.get(k) not in (None, 0, "0")
        }
        if dropped:
            attributes["otlp.dropped"] = dropped
        if service_name:
            attributes["service.name"] = service_name

        return CanonicalEvent(
            event_id=span_id,
            original_event_id=span_id,
            parent_event_id=parent,
            original_parent_id=parent_raw if isinstance(parent_raw, str) else None,
            timestamp=timestamp,
            actor=actor,
            action=action,
            tool=tool,
            resource=resource,
            permission_context=permission_context,
            execution_result=execution_result,
            source_system=f"opentelemetry/{service_name}" if service_name else "opentelemetry",
            data_classification=_classification_from_attributes(merged),
            source_adapter=self.name,
            attributes={**{k: v for k, v in attributes.items() if v is not None}, "source_trace_id": trace_id},
        )
