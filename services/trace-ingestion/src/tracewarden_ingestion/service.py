"""Ingestion service: the use-case layer shared by the HTTP API and CLI.

Owns adapter dispatch, idempotency, normalization and the stored submission
record. Thread-safe: concurrent submissions with one idempotency key
serialize on a per-key lock and the second one replays the first result.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Iterator

from .canonical import AdapterRegistry, default_registry
from .codes import IngestionErrorCode, IngestionFailure
from .config import Settings
from .jsonio import HardenedJSONError, check_limits
from .normalize import NormalizationResult, Normalizer
from .storage import StorageBackend, build_storage, canonical_json_bytes


@dataclass
class SubmissionRecord:
    submission_id: str
    tenant_id: str
    idempotency_key: str | None
    request_fingerprint: str
    trace_id: str
    created_at: str
    result: NormalizationResult
    status: str = "accepted"

    def summary(self) -> dict[str, Any]:
        return {
            "submission_id": self.submission_id,
            "trace_id": self.trace_id,
            "status": self.status,
            "idempotency_key": self.idempotency_key,
            "created_at": self.created_at,
            "artifact": {
                "key": self.result.artifact_key,
                "sha256": self.result.artifact_sha256,
                "size": self.result.artifact_size,
            },
        }


def fingerprint(adapter: str, payload: Any, extra: dict[str, Any] | None = None) -> str:
    body = canonical_json_bytes({"adapter": adapter, "payload": payload, **(extra or {})})
    return hashlib.sha256(body).hexdigest()


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        *,
        storage: StorageBackend | None = None,
        registry: AdapterRegistry | None = None,
        normalizer: Normalizer | None = None,
        max_records: int = 10_000,
    ):
        self.settings = settings
        self.storage = storage or build_storage(settings)
        self.registry = registry or default_registry()
        self.normalizer = normalizer or Normalizer(settings, self.storage)
        self._records: OrderedDict[str, SubmissionRecord] = OrderedDict()
        self._by_trace: dict[tuple[str, str], str] = {}
        self._by_idempotency: dict[str, str] = {}
        self._max_records = max_records
        self._lock = threading.RLock()
        self._key_locks: dict[str, tuple[threading.Lock, int]] = {}
        # Storage-backed restart recovery. Manifests are the durable source of
        # truth; indexes/records are repopulated lazily on an idempotency miss.
        self._recovered = False
        self._recovered_meta: dict[str, dict[str, Any]] = {}

    # --- public -----------------------------------------------------------
    def submit(
        self,
        payload: Any,
        *,
        adapter: str = "structured-json",
        tenant_id: str = "default",
        trace_id: str | None = None,
        source_system: str | None = None,
        schema_version: str | None = None,
        data_classification: str | None = None,
        submitted_at: datetime | None = None,
        idempotency_key: str | None = None,
        submission_id: str | None = None,
    ) -> tuple[SubmissionRecord, bool]:
        """Returns (record, replayed). Raises IngestionFailure on rejection."""
        adapter_impl = self.registry.get(adapter)

        # Hardening pass over already-parsed payloads (HTTP parses the body
        # through loads_hardened; CLI callers may pass Python objects).
        try:
            check_limits(
                payload,
                max_depth=self.settings.max_json_depth,
                max_string_length=self.settings.max_string_length,
            )
        except HardenedJSONError as exc:
            raise IngestionFailure(exc.code, exc.message) from exc
        if schema_version is not None and not adapter_impl.supports(schema_version):
            raise IngestionFailure(
                IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION,
                f"schema_version {schema_version!r} is not supported by adapter {adapter!r}; "
                f"supported: {', '.join(sorted(adapter_impl.supported_versions))}",
                pointer="/schema_version",
            )
        if submitted_at is not None:
            if submitted_at.tzinfo is None or submitted_at.utcoffset() is None:
                raise IngestionFailure(
                    IngestionErrorCode.INVALID_ENVELOPE,
                    "submitted_at must include a timezone",
                    pointer="/submitted_at",
                )
            submitted_at = submitted_at.astimezone(timezone.utc)

        fp = fingerprint(adapter, payload, {
            "trace_id": trace_id,
            "source_system": source_system,
            "schema_version": schema_version,
            "data_classification": data_classification,
            "submitted_at": submitted_at.isoformat() if submitted_at else None,
        })

        if idempotency_key is None:
            record = self._process(
                adapter_impl, payload, tenant_id=tenant_id, trace_id=trace_id,
                source_system=source_system, schema_version=schema_version,
                data_classification=data_classification, idempotency_key=None,
                submission_id=submission_id, submitted_at=submitted_at,
                fingerprint_value=fp,
            )
            return record, False

        with self._serialize_key(tenant_id, idempotency_key):
            existing = self._lookup_idempotent(tenant_id, idempotency_key)
            if existing is not None:
                if existing.request_fingerprint != fp:
                    raise IngestionFailure(
                        IngestionErrorCode.IDEMPOTENCY_CONFLICT,
                        "idempotency key was already used with a different payload",
                    )
                return existing, True
            record = self._process(
                adapter_impl, payload, tenant_id=tenant_id, trace_id=trace_id,
                source_system=source_system, schema_version=schema_version,
                data_classification=data_classification, idempotency_key=idempotency_key,
                submission_id=submission_id, submitted_at=submitted_at,
                fingerprint_value=fp,
            )
            return record, False

    def get_submission(self, tenant_id: str, submission_id: str) -> SubmissionRecord | None:
        with self._lock:
            record = self._records.get(submission_id)
            if record is None or record.tenant_id != tenant_id:
                return None
            self._records.move_to_end(submission_id)
            return record

    def get_by_trace(self, tenant_id: str, trace_id: str) -> SubmissionRecord | None:
        with self._lock:
            submission_id = self._by_trace.get((tenant_id, trace_id))
            record = self._records.get(submission_id) if submission_id else None
            if record is not None:
                self._records.move_to_end(submission_id)
            return record

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "submissions": len(self._records),
                "traces": len(self._by_trace),
                "idempotency_keys": len(self._by_idempotency),
            }

    # --- internals --------------------------------------------------------
    def _process(
        self,
        adapter_impl: Any,
        payload: Any,
        *,
        tenant_id: str,
        trace_id: str | None,
        source_system: str | None,
        schema_version: str | None,
        data_classification: str | None,
        idempotency_key: str | None,
        submission_id: str | None,
        submitted_at: datetime | None,
        fingerprint_value: str,
    ) -> SubmissionRecord:
        result = adapter_impl.adapt(payload) if not _accepts_schema(adapter_impl) else (
            adapter_impl.adapt(payload, schema_version=schema_version)
        )
        now = submitted_at or datetime.now(tz=timezone.utc)
        sub_id = submission_id or "sub_" + hashlib.sha256(
            (fingerprint_value + (idempotency_key or "") + now.isoformat()).encode()
        ).hexdigest()[:24]

        normalized = self.normalizer.normalize(
            result,
            tenant_id=tenant_id,
            adapter_name=adapter_impl.name,
            envelope_trace_id=trace_id,
            envelope_source_system=source_system,
            schema_version=schema_version,
            data_classification=data_classification,
            submitted_at=now,
            submission_id=sub_id,
        )
        record = SubmissionRecord(
            submission_id=sub_id,
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
            request_fingerprint=fingerprint_value,
            trace_id=normalized.trace_id,
            created_at=now.isoformat(),
            result=normalized,
            status="accepted" if not normalized.quarantined else "accepted_quarantined",
        )

        # Persist the submission record as a small artifact for recovery. The
        # idempotency fingerprint is stored alongside the summary so the
        # durable manifest is self-contained for replay/conflict recovery and
        # audit across restarts; summary()/the API response shape is unchanged.
        manifest = record.summary()
        manifest["tenant_id"] = tenant_id
        manifest["request_fingerprint"] = record.request_fingerprint
        self.storage.put(
            self._manifest_key(tenant_id, sub_id), canonical_json_bytes(manifest)
        )

        with self._lock:
            self._records[sub_id] = record
            self._by_trace[(tenant_id, record.trace_id)] = sub_id
            if idempotency_key:
                self._by_idempotency[self._idem_index_key(tenant_id, idempotency_key)] = sub_id
            while len(self._records) > self._max_records:
                _, evicted = self._records.popitem(last=False)
                trace_key = (evicted.tenant_id, evicted.trace_id)
                if self._by_trace.get(trace_key) == evicted.submission_id:
                    self._by_trace.pop(trace_key, None)
                if evicted.idempotency_key:
                    idem_key = self._idem_index_key(evicted.tenant_id, evicted.idempotency_key)
                    if self._by_idempotency.get(idem_key) == evicted.submission_id:
                        self._by_idempotency.pop(idem_key, None)
                self._recovered_meta.pop(evicted.submission_id, None)
        return record

    def _lookup_idempotent(self, tenant_id: str, key: str) -> SubmissionRecord | None:
        with self._lock:
            index = self._idem_index_key(tenant_id, key)
            submission_id = self._by_idempotency.get(index)
            record = self._records.get(submission_id) if submission_id else None
            if record is not None:
                self._records.move_to_end(submission_id)
                return record

            # Cold process restart: in-memory indexes are empty but durable
            # manifests remain in storage. Reload once, then resolve replay.
            self._recover_from_storage_locked()
            submission_id = self._by_idempotency.get(index)
            if not submission_id:
                return None
            record = self._records.get(submission_id)
            if record is not None:
                return record
            meta = self._recovered_meta.get(submission_id)
            # Only fingerprint-bearing manifests can safely replay/conflict;
            # older manifests without a fingerprint are left to reprocess.
            if not meta or not meta.get("request_fingerprint"):
                return None
            record = self._recovered_record(meta)
            self._records[submission_id] = record
            self._recovered_meta.pop(submission_id, None)
            return record

    def _recover_from_storage_locked(self) -> None:
        """Rebuild idempotency/trace indexes from persisted manifests (once).

        Callers hold ``self._lock``. Manifests are small summaries; full event
        artifacts stay content-addressed in storage. Corrupt or unreadable
        entries are skipped so recovery never blocks ingestion. This restores
        cold-restart durability for a single process; cross-replica shared
        locking remains the multi-replica/store boundary (see remediation R-14).
        """
        if self._recovered:
            return
        self._recovered = True
        try:
            storage_keys = self.storage.list("")
        except Exception:
            return
        for storage_key in storage_keys:
            if "/_submissions/" not in storage_key or not storage_key.endswith(".json"):
                continue
            try:
                meta = json.loads(self.storage.get(storage_key).decode("utf-8"))
            except Exception:
                continue
            sub_id = meta.get("submission_id")
            tenant = meta.get("tenant_id")
            if not sub_id or not tenant:
                continue
            self._recovered_meta[sub_id] = meta
            trace_id = meta.get("trace_id")
            if trace_id:
                self._by_trace[(tenant, trace_id)] = sub_id
            idem_key = meta.get("idempotency_key")
            fingerprint = meta.get("request_fingerprint")
            if idem_key and fingerprint:
                self._by_idempotency[self._idem_index_key(tenant, idem_key)] = sub_id

    @staticmethod
    def _recovered_record(meta: dict[str, Any]) -> SubmissionRecord:
        """Replay/summary-capable record reconstructed from a manifest."""
        artifact = meta.get("artifact") or {}
        result = SimpleNamespace(
            artifact_key=artifact.get("key", ""),
            artifact_sha256=artifact.get("sha256", ""),
            artifact_size=artifact.get("size", 0),
        )
        return SubmissionRecord(
            submission_id=meta["submission_id"],
            tenant_id=meta.get("tenant_id", "default"),
            idempotency_key=meta.get("idempotency_key"),
            request_fingerprint=meta.get("request_fingerprint", ""),
            trace_id=meta.get("trace_id", ""),
            created_at=meta.get("created_at", ""),
            result=result,  # type: ignore[arg-type]
            status=meta.get("status", "accepted"),
        )

    @contextmanager
    def _serialize_key(self, tenant_id: str, key: str) -> Iterator[None]:
        index = self._idem_index_key(tenant_id, key)
        with self._lock:
            entry = self._key_locks.get(index)
            lock, references = entry if entry is not None else (threading.Lock(), 0)
            self._key_locks[index] = (lock, references + 1)
        acquired = False
        try:
            lock.acquire()
            acquired = True
            yield
        finally:
            if acquired:
                lock.release()
            with self._lock:
                current_lock, references = self._key_locks[index]
                if references == 1:
                    del self._key_locks[index]
                else:
                    self._key_locks[index] = (current_lock, references - 1)

    @staticmethod
    def _idem_index_key(tenant_id: str, key: str) -> str:
        return f"{tenant_id}\x00{key}"

    @staticmethod
    def _manifest_key(tenant_id: str, submission_id: str) -> str:
        from .storage import safe_segment

        return f"{safe_segment(tenant_id)}/_submissions/{safe_segment(submission_id)}.json"


def _accepts_schema(adapter: Any) -> bool:
    import inspect

    try:
        params = inspect.signature(adapter.adapt).parameters
    except (TypeError, ValueError):
        return False
    return "schema_version" in params
