"""Structured JSON event adapter.

The canonical submission shape is versioned:

``tracewarden-events/1.0``::

    {
      "schema": "tracewarden-events/1.0",   # optional; default for v1
      "trace_id": "t-1",                    # optional, derived when absent
      "source_system": "my-agent",
      "events": [
        {
          "event_id": "e1",
          "parent_event_id": null,
          "timestamp": "2026-01-01T00:00:00Z",
          "actor": "planner",
          "action": "tool.call",
          "tool": "search",
          "resource": "docs",
          "permission_context": "scope=read",
          "input_ref": "blob://in/1",
          "output_ref": "blob://out/1",
          "execution_result": "success",
          "data_classification": "internal"
        }
      ]
    }

Unsupported schema versions are rejected with an actionable issue listing
what this adapter supports. Missing required fields are reported per event
with a JSON pointer, so a producer can fix exactly the offending rows.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..canonical import CLASSIFICATION_ORDER, AdapterResult, CanonicalEvent
from ..codes import IngestionErrorCode, IngestionFailure, IngestionIssue, issue

SUPPORTED_SCHEMAS = frozenset({"tracewarden-events/1.0", "tracewarden-events/1.1"})
SUPPORTED_VERSIONS = frozenset({"1", "1.0", "1.1"})

_RESULTS = {"success", "failure", "denied", "partial", "unknown"}

# Canonical event fields this adapter accepts (extra keys are reported).
_EVENT_FIELDS = {
    "event_id", "parent_event_id", "timestamp", "actor", "action", "tool", "resource",
    "permission_context", "input_ref", "output_ref", "execution_result",
    "data_classification", "integrity_hash", "trace_id", "source_system",
    "timestamp_unix_nano", "attributes",
}


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601 strings or epoch numbers (s/ms/us/ns by magnitude)."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):  # NaN/inf
            return None
        # Heuristic by magnitude: ns ~1e18, us ~1e15, ms ~1e12, s ~1e9.
        abs_value = abs(number)
        if abs_value >= 1e17:
            seconds = number / 1e9
        elif abs_value >= 1e14:
            seconds = number / 1e6
        elif abs_value >= 1e11:
            seconds = number / 1e3
        else:
            seconds = number
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.isdigit() and len(text) >= 16:  # epoch nanos as string
            return parse_timestamp(int(text))
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = datetime.fromisoformat(text)
            except ValueError:
                return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    return None


class StructuredJsonAdapter:
    name = "structured-json"
    description = (
        "Versioned TRACEWARDEN event document (tracewarden-events/1.0|1.1) with precise "
        "per-event rejection reports."
    )
    supported_versions = SUPPORTED_VERSIONS

    def supports(self, schema_version: str | None) -> bool:
        if schema_version is None:
            return True
        return schema_version.split(".")[0] == "1" and schema_version in SUPPORTED_VERSIONS

    def adapt(self, payload: Any, *, schema_version: str | None = None) -> AdapterResult:
        if not isinstance(payload, dict):
            raise IngestionFailure(
                IngestionErrorCode.ADAPTER_ERROR,
                "structured-json payload must be an object",
                pointer="",
            )
        document_schema = payload.get("schema")
        if document_schema is not None:
            if not isinstance(document_schema, str):
                raise IngestionFailure(
                    IngestionErrorCode.MALFORMED_EVENT,
                    "schema must be a string",
                    pointer="/schema",
                )
            if document_schema not in SUPPORTED_SCHEMAS:
                raise IngestionFailure(
                    IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION,
                    f"schema {document_schema!r} is not supported; "
                    f"supported: {', '.join(sorted(SUPPORTED_SCHEMAS))}. "
                    "Migrate the producer to tracewarden-events/1.x.",
                    pointer="/schema",
                )
        else:
            document_schema = "tracewarden-events/1.0"

        events_raw = payload.get("events")
        issues: list[IngestionIssue] = []
        if not isinstance(events_raw, list):
            raise IngestionFailure(
                IngestionErrorCode.MALFORMED_EVENT,
                "events must be a list",
                pointer="/events",
            )

        trace_id = payload.get("trace_id") if isinstance(payload.get("trace_id"), str) else None
        source_system = (
            payload.get("source_system")
            if isinstance(payload.get("source_system"), str) and payload.get("source_system")
            else None
        )

        events: list[CanonicalEvent] = []
        for index, raw in enumerate(events_raw):
            pointer = f"/events/{index}"
            event = self._map_event(raw, pointer, issues, source_system)
            if event is not None:
                events.append(event)


        minor = document_schema.rsplit("/", 1)[-1]
        return AdapterResult(
            events=events,
            trace_id=trace_id,
            source_system=source_system,
            schema_version=minor,
            issues=issues,
        )

    def _map_event(
        self,
        raw: Any,
        pointer: str,
        issues: list[IngestionIssue],
        default_source: str | None,
    ) -> CanonicalEvent | None:
        if not isinstance(raw, dict):
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "event is not an object", pointer=pointer
            ))
            return None

        event_id = raw.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "event_id is required and must be a non-empty string",
                pointer=f"{pointer}/event_id",
            ))
            return None

        timestamp = parse_timestamp(raw.get("timestamp"))
        if raw.get("timestamp") is None and raw.get("timestamp_unix_nano") is not None:
            timestamp = parse_timestamp(raw.get("timestamp_unix_nano"))
        if timestamp is None:
            issues.append(issue(
                IngestionErrorCode.MISSING_TIMESTAMP
                if raw.get("timestamp") is None
                else IngestionErrorCode.INVALID_TIMESTAMP,
                "event has no timestamp" if raw.get("timestamp") is None
                else "event timestamp could not be parsed",
                pointer=f"{pointer}/timestamp",
                event_id=event_id,
            ))
            return None

        actor = raw.get("actor")
        action = raw.get("action")
        if not isinstance(actor, str) or not actor:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "actor is required", pointer=f"{pointer}/actor",
                event_id=event_id,
            ))
            return None
        if not isinstance(action, str) or not action:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT, "action is required", pointer=f"{pointer}/action",
                event_id=event_id,
            ))
            return None

        parent = raw.get("parent_event_id")
        if parent is not None and (not isinstance(parent, str) or not parent):
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT,
                "parent_event_id must be a non-empty string or null",
                pointer=f"{pointer}/parent_event_id",
                event_id=event_id,
            ))
            parent = None

        result = raw.get("execution_result", "unknown")
        if result not in _RESULTS:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT,
                f"execution_result {result!r} is not one of {sorted(_RESULTS)}",
                pointer=f"{pointer}/execution_result",
                event_id=event_id,
            ))
            result = "unknown"

        classification = raw.get("data_classification", "internal")
        if classification not in CLASSIFICATION_ORDER:
            issues.append(issue(
                IngestionErrorCode.MALFORMED_EVENT,
                f"data_classification {classification!r} is not one of {list(CLASSIFICATION_ORDER)}",
                pointer=f"{pointer}/data_classification",
                event_id=event_id,
            ))
            classification = "internal"

        for key in raw:
            if key not in _EVENT_FIELDS:
                issues.append(issue(
                    IngestionErrorCode.MALFORMED_EVENT,
                    f"unknown event field {key!r} (strict schema)",
                    pointer=f"{pointer}/{key}",
                    event_id=event_id,
                ))

        raw_source = raw.get("source_system")
        return CanonicalEvent(
            event_id=event_id,
            original_event_id=event_id,
            parent_event_id=parent,
            original_parent_id=parent,
            timestamp=timestamp,
            actor=actor,
            action=action,
            tool=raw.get("tool") if isinstance(raw.get("tool"), str) else None,
            resource=raw.get("resource") if isinstance(raw.get("resource"), str) else None,
            permission_context=(
                raw.get("permission_context")
                if isinstance(raw.get("permission_context"), str)
                else None
            ),
            input_ref=raw.get("input_ref") if isinstance(raw.get("input_ref"), str) else None,
            output_ref=raw.get("output_ref") if isinstance(raw.get("output_ref"), str) else None,
            execution_result=result,
            integrity_hash=(
                raw.get("integrity_hash") if isinstance(raw.get("integrity_hash"), str) else None
            ),
            data_classification=classification,
            source_system=(
                raw_source if isinstance(raw_source, str) and raw_source
                else default_source or "structured-json"
            ),
            source_adapter=self.name,
            attributes={"attributes": raw.get("attributes")} if raw.get("attributes") else {},
        )
