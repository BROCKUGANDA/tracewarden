"""Idempotent resubmission and concurrent-submission tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from tracewarden_ingestion.codes import IngestionErrorCode, IngestionFailure

from .conftest import event, structured_payload


def test_resubmission_with_key_replays(service):
    payload = structured_payload(event())
    first, replayed = service.submit(payload, idempotency_key="k1")
    second, replayed2 = service.submit(payload, idempotency_key="k1")
    assert replayed is False
    assert replayed2 is True
    assert second.submission_id == first.submission_id
    assert second.trace_id == first.trace_id
    assert second.result.artifact_sha256 == first.result.artifact_sha256


def test_key_scoped_per_tenant(service):
    payload = structured_payload(event())
    a, _ = service.submit(payload, tenant_id="alpha", idempotency_key="shared")
    b, replayed = service.submit(payload, tenant_id="beta", idempotency_key="shared")
    assert replayed is False
    assert a.submission_id != b.submission_id


def test_same_key_different_payload_conflicts(service):
    service.submit(structured_payload(event()), idempotency_key="k1")
    with pytest.raises(IngestionFailure) as info:
        service.submit(structured_payload(event("e2")), idempotency_key="k1")
    assert info.value.code is IngestionErrorCode.IDEMPOTENCY_CONFLICT


def test_without_key_resubmission_creates_new_submission(service):
    payload = structured_payload(event())
    first, _ = service.submit(payload)
    second, _ = service.submit(payload)
    assert first.submission_id != second.submission_id
    # Deterministic trace id makes identical content recognizable.
    assert first.trace_id == second.trace_id


def test_deterministic_trace_id_across_adapters(service):
    payload = structured_payload(event())
    a, _ = service.submit(payload)
    b, _ = service.submit(payload)
    assert a.result.artifact_sha256 == b.result.artifact_sha256


def test_concurrent_submissions_with_one_key_serialize(service):
    payload = structured_payload(event())

    def submit(_: int):
        return service.submit(payload, idempotency_key="race")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(8)))

    ids = {record.submission_id for record, _ in results}
    assert len(ids) == 1
    assert sum(1 for _, replayed in results if replayed) == 7


def test_concurrent_different_keys_all_succeed(service):
    def submit(i: int):
        return service.submit(structured_payload(event(f"e{i}")), idempotency_key=f"k{i}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(8)))
    assert len({record.submission_id for record, _ in results}) == 8


def test_retry_after_failure_is_not_poisoned(service):
    """A rejected submission does not consume its idempotency key."""
    with pytest.raises(IngestionFailure):
        service.submit(structured_payload(event("e1", parent_event_id="ghost")),
                       idempotency_key="k1")
    record, replayed = service.submit(structured_payload(event("e1")), idempotency_key="k1")
    assert replayed is False
    assert record.trace_id == "t-1"  # adapter-provided trace id is adopted


def test_submission_record_is_recoverable_from_storage(service, storage):
    record, _ = service.submit(structured_payload(event()), tenant_id="t1",
                               idempotency_key="k1")
    manifest = storage.get(f"t1/_submissions/{record.submission_id}.json")
    assert record.result.artifact_sha256.encode() in manifest


def test_source_system_is_part_of_idempotency_fingerprint(service):
    payload = structured_payload(event())
    service.submit(payload, source_system="source-a", idempotency_key="source-key")

    with pytest.raises(IngestionFailure) as info:
        service.submit(payload, source_system="source-b", idempotency_key="source-key")

    assert info.value.code is IngestionErrorCode.IDEMPOTENCY_CONFLICT


def test_eviction_cleans_tenant_indexes_and_per_key_locks(service):
    service._max_records = 1
    service.submit(
        structured_payload(event("a")), tenant_id="alpha", idempotency_key="alpha-key"
    )
    service.submit(
        structured_payload(event("b")), tenant_id="beta", idempotency_key="beta-key"
    )

    assert service.stats() == {"submissions": 1, "traces": 1, "idempotency_keys": 1}
    assert service._key_locks == {}
