"""Canonical normalization pipeline.

Turns adapter output into a stored, hashed artifact:

1. assign/adopt trace ids (adapter-provided, envelope-provided, else
   deterministically derived from event content so identical resubmissions
   map to the same trace),
2. run integrity checks on canonical events,
3. redact sensitive text (audit trail of pointers, no values),
4. scan for prompt injection and quarantine affected events,
5. apply data-minimization ceilings and data_classification tagging,
6. serialize to a canonical JSON artifact, hash it, store it via the
   StorageBackend, and record the submission for idempotent replay.

The pipeline is synchronous and side-effect free except for the storage
write and submission record; the service layer wraps it with locking for
concurrent idempotency.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from tracewarden_core.models import Trace, TraceEvent

from .canonical import (
    CLASSIFICATION_ORDER,
    AdapterResult,
    CanonicalEvent,
    classification_rank,
    max_classification,
)
from .codes import IngestionErrorCode, IngestionFailure, IngestionIssue, issue
from .config import Settings
from .integrity import check_integrity, check_schema_version, primary_code
from .quarantine import scan_event
from .redaction import RedactionRecord, Redactor
from .storage import StorageBackend, canonical_json_bytes, sha256_hex

NORMALIZER_VERSION = "1.0.0"
ARTIFACT_SCHEMA = "tracewarden.ingestion.artifact/1.0"


def assign_trace_id(result: AdapterResult, envelope_trace_id: str | None) -> str:
    if envelope_trace_id:
        return envelope_trace_id
    if result.trace_id:
        return result.trace_id
    source_ids = {
        e.attributes.get("source_trace_id") for e in result.events
    } - {None}
    if len(source_ids) == 1:
        # A single native trace id (e.g. OTLP traceId) is adopted verbatim.
        return str(next(iter(source_ids)))
    # Deterministic derivation: same events -> same trace id (idempotent replay).
    digest = hashlib.sha256()
    for event in sorted(result.events, key=lambda e: (e.timestamp, e.event_id)):
        digest.update(event.event_id.encode())
        digest.update(b"\x00")
        digest.update(event.timestamp.isoformat().encode())
        digest.update(b"\x00")
        digest.update(event.action.encode())
        digest.update(b"\x01")
    return "trc_" + digest.hexdigest()[:32]


@dataclass
class NormalizationResult:
    trace_id: str
    source_system: str
    schema_version: str
    submitted_at: datetime
    events: list[CanonicalEvent]
    artifact: dict[str, Any]
    artifact_key: str
    artifact_sha256: str
    artifact_size: int
    redaction_records: list[RedactionRecord] = field(default_factory=list)
    quarantine: list[dict[str, Any]] = field(default_factory=list)
    issues: list[IngestionIssue] = field(default_factory=list)
    event_id_map: dict[str, dict[str, str | None]] = field(default_factory=dict)

    @property
    def quarantined(self) -> bool:
        return bool(self.quarantine)

    def core_trace(self) -> dict[str, Any]:
        trace = Trace(
            trace_id=self.trace_id,
            schema_version=self.schema_version,
            source_system=self.source_system,
            submitted_at=self.submitted_at,
            events=Normalizer._to_core_events(self.trace_id, self.events),
        )
        return trace.model_dump(mode="json")

    @property
    def data_classification(self) -> str:
        return self.artifact["trace"]["data_classification"]

    def status_payload(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "status": "accepted" if not self.quarantined else "accepted_quarantined",
            "source_system": self.source_system,
            "schema_version": self.schema_version,
            "event_count": len(self.events),
            "data_classification": self.data_classification,
            "artifact": {
                "key": self.artifact_key,
                "sha256": self.artifact_sha256,
                "size": self.artifact_size,
            },
            "redaction": {
                "count": len(self.redaction_records),
                "fields": [r.as_dict() for r in self.redaction_records],
            },
            "quarantine": self.quarantine,
            "issues": [i.as_dict() for i in self.issues],
        }


class Normalizer:
    def __init__(self, settings: Settings, storage: StorageBackend, redactor: Redactor | None = None):
        self.settings = settings
        self.storage = storage
        self.redactor = redactor or Redactor.from_settings(settings)

    # --- public -----------------------------------------------------------
    def normalize(
        self,
        result: AdapterResult,
        *,
        tenant_id: str,
        adapter_name: str,
        envelope_trace_id: str | None = None,
        envelope_source_system: str | None = None,
        schema_version: str | None = None,
        data_classification: str | None = None,
        submitted_at: datetime | None = None,
        submission_id: str | None = None,
    ) -> NormalizationResult:
        settings = self.settings
        # Schema gate before anything else.
        declared_version = schema_version or result.schema_version
        issues = list(result.issues)
        issues.extend(check_schema_version(declared_version, settings.supported_majors))

        trace_id = assign_trace_id(result, envelope_trace_id)
        integrity = check_integrity(
            result.events,
            # Compare only against a declared id: a derived id comes from the
            # events themselves, so it can never mismatch.
            trace_id=envelope_trace_id or result.trace_id,
            max_events=settings.max_events,
            max_parent_depth=settings.max_parent_depth,
        )
        issues.extend(integrity.issues)
        if issues:
            # adapter-level issues are the root cause; integrity issues are
            # consequences (e.g. empty trace because every event was unmappable).
            code = (
                primary_code(result.issues) or primary_code(issues)
                or IngestionErrorCode.MALFORMED_EVENT
            )
            raise IngestionFailure(
                code,
                f"{len(issues)} issue(s) rejected the trace",
                issues=issues,
            )

        source_system = envelope_source_system or result.source_system or "unknown"
        submitted = submitted_at or datetime.now(tz=timezone.utc)
        if submitted.tzinfo is None or submitted.utcoffset() is None:
            raise IngestionFailure(
                IngestionErrorCode.INVALID_ENVELOPE,
                "submitted_at must include a timezone",
                pointer="/submitted_at",
            )
        submitted = submitted.astimezone(timezone.utc)

        events: list[CanonicalEvent] = []
        redaction_records: list[RedactionRecord] = []
        quarantine: list[dict[str, Any]] = []
        event_issues: list[IngestionIssue] = []

        requested_class = data_classification or "internal"
        if requested_class not in CLASSIFICATION_ORDER:
            raise IngestionFailure(
                IngestionErrorCode.MALFORMED_EVENT,
                f"data_classification {requested_class!r} is not one of {list(CLASSIFICATION_ORDER)}",
                pointer="/data_classification",
            )

        for index, event in enumerate(result.events):
            pointer = f"/events/{index}"
            # Tag with the most sensitive of: the source's own tag, the
            # submission's requested class, capped by the deployment ceiling.
            classification = max_classification(
                event.data_classification, requested_class
            )
            ceiling = settings.max_data_classification
            if classification_rank(classification) > classification_rank(ceiling):
                classification = ceiling

            redacted = self.redactor.redact_value(event.text_fields(), pointer)
            redaction_records.extend(redacted.records)
            text = redacted.value

            verdict = scan_event(event) if settings.quarantine_enabled else None
            if verdict is not None and verdict.quarantined:
                classification = max_classification(classification, settings.quarantine_classification)
                quarantine.append({
                    "event_id": event.event_id,
                    "signals": verdict.signals,
                    "fields": verdict.fields,
                    "data_classification": classification,
                })
                event_issues.append(issue(
                    IngestionErrorCode.PROMPT_INJECTION_QUARANTINED,
                    f"event {event.event_id!r} contains instruction-like content "
                    f"({', '.join(verdict.signals)}); quarantined",
                    event_id=event.event_id,
                    pointer=pointer,
                ))

            attributes_redacted = self.redactor.redact_value(event.attributes, pointer + "/attributes")
            redaction_records.extend(attributes_redacted.records)

            refs_redacted = self.redactor.redact_value(
                {
                    "tool": event.tool,
                    "input_ref": event.input_ref,
                    "output_ref": event.output_ref,
                    "source_system": event.source_system,
                },
                pointer,
            )
            redaction_records.extend(refs_redacted.records)
            refs = refs_redacted.value

            events.append(CanonicalEvent(
                event_id=event.event_id,
                timestamp=event.timestamp,
                actor=text.get("actor", event.actor),
                action=text.get("action", event.action),
                source_system=refs.get("source_system") or source_system,
                parent_event_id=event.parent_event_id,
                tool=refs.get("tool"),
                resource=text.get("resource"),
                permission_context=text.get("permission_context"),
                input_ref=refs.get("input_ref"),
                output_ref=refs.get("output_ref"),
                execution_result=event.execution_result,
                data_classification=classification,
                integrity_hash=event.integrity_hash,
                original_event_id=event.original_event_id,
                original_parent_id=event.original_parent_id,
                source_adapter=event.source_adapter or adapter_name,
                attributes=attributes_redacted.value,
            ))

        trace_events = self._to_core_events(trace_id, events)
        self._assert_core_valid(trace_id, declared_version or "1.0.0", source_system, submitted, trace_events)

        trace_classification = max_classification(*(e.data_classification for e in events))
        event_id_map = {
            e.event_id: {
                "original_event_id": e.original_event_id,
                "original_parent_id": e.original_parent_id,
            }
            for e in events
        }

        # Content-addressed: only content-derived data goes into the hashed
        # artifact (no submission id or wall-clock time), so an identical
        # resubmission yields the same sha256 and storage key.
        artifact: dict[str, Any] = {
            "artifact_schema": ARTIFACT_SCHEMA,
            "normalizer_version": NORMALIZER_VERSION,
            "tenant_id": tenant_id,
            "adapter": adapter_name,
            "trace": {
                "trace_id": trace_id,
                "schema_version": declared_version or "1.0.0",
                "source_system": source_system,
                "data_classification": trace_classification,
                "event_count": len(events),
            },
            "integrity": {
                "event_ids_unique": True,
                "parents_resolved": True,
                "acyclic": True,
                "event_id_map": event_id_map,
            },
            "redaction": {
                "applied": bool(redaction_records),
                "count": len(redaction_records),
                "fields": [r.as_dict() for r in redaction_records],
            },
            "quarantine": quarantine,
            "events": [self._event_dict(e) for e in events],
            "issues": [i.as_dict() for i in event_issues],
        }

        data = canonical_json_bytes(artifact)
        artifact_sha256 = sha256_hex(data)
        key = self.artifact_key(tenant_id, trace_id, artifact_sha256)
        stored = self.storage.put(key, data)

        return NormalizationResult(
            trace_id=trace_id,
            source_system=source_system,
            schema_version=declared_version or "1.0.0",
            submitted_at=submitted,
            events=events,
            artifact=artifact,
            artifact_key=stored.key,
            artifact_sha256=stored.sha256,
            artifact_size=stored.size,
            redaction_records=redaction_records,
            quarantine=quarantine,
            issues=event_issues,
            event_id_map=event_id_map,
        )

    # --- helpers ----------------------------------------------------------
    @staticmethod
    def artifact_key(tenant_id: str, trace_id: str, sha256: str) -> str:
        from .storage import safe_segment

        return f"{safe_segment(tenant_id)}/{safe_segment(trace_id)}/trace-{sha256}.json"

    @staticmethod
    def _event_dict(event: CanonicalEvent) -> dict[str, Any]:
        out: dict[str, Any] = {
            "event_id": event.event_id,
            "parent_event_id": event.parent_event_id,
            "timestamp": event.timestamp.isoformat(),
            "actor": event.actor,
            "action": event.action,
            "tool": event.tool,
            "resource": event.resource,
            "permission_context": event.permission_context,
            "input_ref": event.input_ref,
            "output_ref": event.output_ref,
            "execution_result": event.execution_result,
            "source_system": event.source_system,
            "integrity_hash": event.integrity_hash,
            "data_classification": event.data_classification,
            "provenance": {
                "adapter": event.source_adapter,
                "original_event_id": event.original_event_id,
                "original_parent_id": event.original_parent_id,
            },
        }
        if event.attributes:
            out["attributes"] = event.attributes
        return out

    @staticmethod
    def _to_core_events(trace_id: str, events: list[CanonicalEvent]) -> list[TraceEvent]:
        return [
            TraceEvent(
                event_id=e.event_id,
                trace_id=trace_id,
                parent_event_id=e.parent_event_id,
                timestamp=e.timestamp,
                actor=e.actor,
                action=e.action,
                tool=e.tool,
                resource=e.resource,
                permission_context=e.permission_context,
                input_ref=e.input_ref,
                output_ref=e.output_ref,
                execution_result=e.execution_result,  # type: ignore[arg-type]
                source_system=e.source_system,
                integrity_hash=e.integrity_hash,
                data_classification=e.data_classification,
            )
            for e in events
        ]

    @staticmethod
    def _assert_core_valid(
        trace_id: str,
        schema_version: str,
        source_system: str,
        submitted_at: datetime,
        events: list[TraceEvent],
    ) -> None:
        """Final gate: the normalized trace must satisfy the shared core model."""
        try:
            Trace(
                trace_id=trace_id,
                schema_version=schema_version,
                source_system=source_system,
                submitted_at=submitted_at,
                events=events,
            )
        except Exception as exc:  # pydantic ValidationError
            raise IngestionFailure(
                IngestionErrorCode.MALFORMED_EVENT,
                f"normalized trace failed core model validation: {exc}",
            ) from exc
