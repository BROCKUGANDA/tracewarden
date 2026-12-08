"""Stable ingestion failure catalog (section 22 ingestion failure codes).

Every rejection the ingestion gate can produce is identified by a stable
``TW-ING-<n>`` code. Codes never change meaning once published; new failure
modes get new numbers. The machine-readable catalog is :data:`CATALOG` and the
human-readable mirror lives in ``docs/ingestion-failure-catalog.md``.

The ``name`` of a schema/integrity entry matches the corresponding issue code
in ``@tracewarden/shared-types`` ``validateTrace`` / ``tracewarden-core``
(``duplicate_event_id``, ``invalid_parent``, ``missing_timestamp``, ``cycle``,
``unsupported_schema_version``, ``malformed_event``) so callers can reason
about one vocabulary across TypeScript and Python.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class IngestionErrorCode(StrEnum):
    # Transport / envelope / upload (1xx)
    EMPTY_BODY = "TW-ING-001"
    INVALID_JSON = "TW-ING-002"
    PAYLOAD_TOO_LARGE = "TW-ING-003"
    UNSUPPORTED_MEDIA_TYPE = "TW-ING-004"
    UNSUPPORTED_CONTENT_ENCODING = "TW-ING-005"
    UNKNOWN_ADAPTER = "TW-ING-006"
    ADAPTER_ERROR = "TW-ING-007"
    INVALID_ENVELOPE = "TW-ING-008"
    RATE_LIMITED = "TW-ING-009"
    IDEMPOTENCY_CONFLICT = "TW-ING-010"
    UPLOAD_NOT_FOUND = "TW-ING-011"
    UPLOAD_INCOMPLETE = "TW-ING-012"
    UPLOAD_OFFSET_MISMATCH = "TW-ING-013"
    UPLOAD_CHECKSUM_MISMATCH = "TW-ING-014"
    UPLOAD_EXPIRED = "TW-ING-015"
    UPLOAD_TOO_LARGE = "TW-ING-016"

    # Schema / structural integrity (2xx)
    UNSUPPORTED_SCHEMA_VERSION = "TW-ING-101"
    MALFORMED_EVENT = "TW-ING-102"
    MISSING_TIMESTAMP = "TW-ING-103"
    DUPLICATE_EVENT_ID = "TW-ING-104"
    INVALID_PARENT = "TW-ING-105"
    CYCLE = "TW-ING-106"
    EMPTY_TRACE = "TW-ING-107"
    TRACE_ID_MISMATCH = "TW-ING-108"
    TOO_MANY_EVENTS = "TW-ING-109"
    NESTING_TOO_DEEP = "TW-ING-110"
    INVALID_TIMESTAMP = "TW-ING-111"

    # Parser hardening / security (3xx)
    PARSE_DEPTH_EXCEEDED = "TW-ING-301"
    STRING_TOO_LONG = "TW-ING-302"
    DUPLICATE_JSON_KEY = "TW-ING-303"
    NON_FINITE_NUMBER = "TW-ING-304"
    PROMPT_INJECTION_QUARANTINED = "TW-ING-305"


@dataclass(frozen=True)
class FailureSpec:
    code: IngestionErrorCode
    name: str
    http_status: int
    category: str
    description: str
    remediation: str
    fatal: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "name": self.name,
            "http_status": self.http_status,
            "category": self.category,
            "description": self.description,
            "remediation": self.remediation,
            "fatal": self.fatal,
        }


_SPECS = [
    # --- transport / envelope / upload -------------------------------------
    FailureSpec(
        IngestionErrorCode.EMPTY_BODY, "empty_body", 400, "transport",
        "The request body was empty.",
        "Send a JSON submission envelope or adapter payload.",
    ),
    FailureSpec(
        IngestionErrorCode.INVALID_JSON, "invalid_json", 400, "transport",
        "The request body is not valid JSON.",
        "Fix the JSON syntax; the error detail reports the offending position.",
    ),
    FailureSpec(
        IngestionErrorCode.PAYLOAD_TOO_LARGE, "payload_too_large", 413, "limit",
        "The submission exceeds the configured maximum payload size.",
        "Reduce the trace size or raise TW_INGESTION_MAX_PAYLOAD_BYTES; split large traces.",
    ),
    FailureSpec(
        IngestionErrorCode.UNSUPPORTED_MEDIA_TYPE, "unsupported_media_type", 415, "transport",
        "The Content-Type is not accepted.",
        "Send application/json (or text/plain for pre-serialized JSON payloads).",
    ),
    FailureSpec(
        IngestionErrorCode.UNSUPPORTED_CONTENT_ENCODING, "unsupported_content_encoding", 415,
        "transport",
        "The Content-Encoding is not accepted.",
        "Send the body uncompressed or with gzip/deflate.",
    ),
    FailureSpec(
        IngestionErrorCode.UNKNOWN_ADAPTER, "unknown_adapter", 400, "adapter",
        "No adapter with the requested name is registered.",
        "GET /api/v1/adapters lists the registered adapter names.",
    ),
    FailureSpec(
        IngestionErrorCode.ADAPTER_ERROR, "adapter_error", 422, "adapter",
        "The selected adapter could not map the payload onto canonical events.",
        "Check the adapter's documented input shape in the service README.",
    ),
    FailureSpec(
        IngestionErrorCode.INVALID_ENVELOPE, "invalid_envelope", 400, "transport",
        "The submission envelope is malformed.",
        "Send {\"adapter\": str, \"payload\": object, optional trace_id/source_system/"
        "schema_version/data_classification/idempotency_key}.",
    ),
    FailureSpec(
        IngestionErrorCode.RATE_LIMITED, "rate_limited", 429, "limit",
        "The tenant exceeded its ingestion rate limit.",
        "Retry after the Retry-After header; request a quota increase if sustained.",
    ),
    FailureSpec(
        IngestionErrorCode.IDEMPOTENCY_CONFLICT, "idempotency_conflict", 409, "idempotency",
        "The idempotency key was already used with different content.",
        "Use a new idempotency key for the changed payload, or resend the original.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_NOT_FOUND, "upload_not_found", 404, "upload",
        "The upload session does not exist.",
        "Create a session with POST /api/v1/uploads.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_INCOMPLETE, "upload_incomplete", 409, "upload",
        "The upload session has not received all bytes yet.",
        "Append the remaining bytes then POST /api/v1/uploads/{id}/complete.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_OFFSET_MISMATCH, "upload_offset_mismatch", 409, "upload",
        "The appended chunk does not start at the current upload offset.",
        "GET /api/v1/uploads/{id} for the current offset and resume from there.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_CHECKSUM_MISMATCH, "upload_checksum_mismatch", 422, "upload",
        "The declared sha256 of the completed upload does not match the received bytes.",
        "Abort the session and re-upload the payload.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_EXPIRED, "upload_expired", 410, "upload",
        "The upload session expired before completion.",
        "Create a new session and re-upload.",
    ),
    FailureSpec(
        IngestionErrorCode.UPLOAD_TOO_LARGE, "upload_too_large", 413, "limit",
        "The upload session exceeds its maximum size.",
        "Split the trace or create a session with a larger limit (bounded by config).",
    ),
    # --- schema / structural integrity -------------------------------------
    FailureSpec(
        IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION, "unsupported_schema_version", 422, "schema",
        "The payload schema version is not supported by this adapter.",
        "Use a supported major version (see GET /api/v1/adapters); migrate older payloads.",
    ),
    FailureSpec(
        IngestionErrorCode.MALFORMED_EVENT, "malformed_event", 422, "schema",
        "An event or the payload does not match the canonical event schema.",
        "Fix the event fields reported under issues[].pointer.",
    ),
    FailureSpec(
        IngestionErrorCode.MISSING_TIMESTAMP, "missing_timestamp", 422, "schema",
        "An event has no timestamp.",
        "Every event needs an ISO-8601 timestamp with an offset or an epoch value.",
    ),
    FailureSpec(
        IngestionErrorCode.DUPLICATE_EVENT_ID, "duplicate_event_id", 422, "integrity",
        "Two events in the trace share the same event_id.",
        "Event ids must be unique within a trace; regenerate ids for the duplicates.",
    ),
    FailureSpec(
        IngestionErrorCode.INVALID_PARENT, "invalid_parent", 422, "integrity",
        "An event references a parent_event_id that is not in the trace.",
        "Emit the parent event, or set parent_event_id to null for roots.",
    ),
    FailureSpec(
        IngestionErrorCode.CYCLE, "cycle", 422, "integrity",
        "Parent links form a cycle.",
        "A parent graph must be acyclic; fix the back-edge reported in issues[].",
    ),
    FailureSpec(
        IngestionErrorCode.EMPTY_TRACE, "empty_trace", 422, "schema",
        "The trace contains no events.",
        "Submit at least one event.",
    ),
    FailureSpec(
        IngestionErrorCode.TRACE_ID_MISMATCH, "trace_id_mismatch", 422, "integrity",
        "Events belong to a different trace id than the submission declares.",
        "Keep one trace id per submission; split multi-trace payloads.",
    ),
    FailureSpec(
        IngestionErrorCode.TOO_MANY_EVENTS, "too_many_events", 413, "limit",
        "The trace exceeds the configured event cap.",
        "Split the trace or raise TW_INGESTION_MAX_EVENTS.",
    ),
    FailureSpec(
        IngestionErrorCode.NESTING_TOO_DEEP, "nesting_too_deep", 422, "integrity",
        "The event parent chain is deeper than the configured maximum.",
        "Flatten the span hierarchy or raise TW_INGESTION_MAX_PARENT_DEPTH.",
    ),
    FailureSpec(
        IngestionErrorCode.INVALID_TIMESTAMP, "invalid_timestamp", 422, "schema",
        "An event timestamp could not be parsed.",
        "Use ISO-8601 with an offset (2026-01-01T00:00:00Z) or epoch seconds/ms/us/ns.",
    ),
    # --- parser hardening / security --------------------------------------
    FailureSpec(
        IngestionErrorCode.PARSE_DEPTH_EXCEEDED, "parse_depth_exceeded", 413, "security",
        "The JSON document nests deeper than the parser hardening limit.",
        "Flatten the payload; deeply nested JSON is rejected to bound parser work.",
    ),
    FailureSpec(
        IngestionErrorCode.STRING_TOO_LONG, "string_too_long", 413, "security",
        "A string value exceeds the configured maximum length.",
        "Reference large content (input_ref/output_ref) instead of inlining it.",
    ),
    FailureSpec(
        IngestionErrorCode.DUPLICATE_JSON_KEY, "duplicate_json_key", 400, "security",
        "A JSON object repeats a key, which can smuggle a second value past parsers.",
        "Serialize each object key once.",
    ),
    FailureSpec(
        IngestionErrorCode.NON_FINITE_NUMBER, "non_finite_number", 400, "security",
        "The JSON contains NaN or Infinity, which are not valid JSON numbers.",
        "Use finite numbers; represent unknown values as null or a string.",
    ),
    FailureSpec(
        IngestionErrorCode.PROMPT_INJECTION_QUARANTINED, "prompt_injection_quarantined", 207,
        "security",
        "Instruction-like content was found in untrusted trace text; the affected events "
        "are quarantined (kept locally, escalated to restricted classification, never "
        "dispatched to the open subnet).",
        "Treat the trace as untrusted; review quarantine[] in the artifact manifest.",
        fatal=False,
    ),
]

CATALOG: dict[IngestionErrorCode, FailureSpec] = {spec.code: spec for spec in _SPECS}

#: Name -> code lookup (names are stable and unique).
CATALOG_BY_NAME: dict[str, FailureSpec] = {spec.name: spec for spec in _SPECS}


@dataclass(frozen=True)
class IngestionIssue:
    """One machine-readable problem, anchored to a JSON pointer when possible."""

    code: IngestionErrorCode
    message: str
    pointer: str | None = None
    event_id: str | None = None
    field: str | None = None

    @property
    def name(self) -> str:
        return CATALOG[self.code].name

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "code": self.code.value,
            "name": self.name,
            "message": self.message,
        }
        if self.pointer is not None:
            out["pointer"] = self.pointer
        if self.event_id is not None:
            out["event_id"] = self.event_id
        if self.field is not None:
            out["field"] = self.field
        return out


class IngestionFailure(Exception):
    """A cataloged ingestion rejection.

    ``code`` is the primary failure code; ``issues`` carries every detail
    (there can be several, e.g. multiple malformed events).
    """

    def __init__(
        self,
        code: IngestionErrorCode,
        detail: str | None = None,
        *,
        issues: list[IngestionIssue] | None = None,
        pointer: str | None = None,
    ):
        self.code = code
        self.spec = CATALOG[code]
        self.detail = detail or self.spec.description
        self.issues = list(issues or [])
        self.pointer = pointer
        super().__init__(f"{code.value} {self.spec.name}: {self.detail}")

    @property
    def http_status(self) -> int:
        return self.spec.http_status

    def as_problem(self) -> dict[str, Any]:
        problem: dict[str, Any] = {
            "type": "about:blank",
            "title": self.spec.name.replace("_", " ").title(),
            "status": self.http_status,
            "code": self.code.value,
            "name": self.spec.name,
            "detail": self.detail,
        }
        if self.pointer is not None:
            problem["pointer"] = self.pointer
        if self.issues:
            problem["issues"] = [issue.as_dict() for issue in self.issues]
        return problem


def issue(
    code: IngestionErrorCode,
    message: str,
    *,
    pointer: str | None = None,
    event_id: str | None = None,
    field: str | None = None,
) -> IngestionIssue:
    return IngestionIssue(code=code, message=message, pointer=pointer, event_id=event_id, field=field)
