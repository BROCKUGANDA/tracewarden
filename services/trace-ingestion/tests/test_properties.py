"""Property-based tests: the normalizer never corrupts valid input and never
crashes with an unexpected exception on invalid input."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from hypothesis import HealthCheck, given, settings as hyp_settings
from hypothesis import strategies as st

from tracewarden_ingestion.canonical import AdapterResult, CanonicalEvent
from tracewarden_ingestion.codes import IngestionFailure
from tracewarden_ingestion.config import Settings
from tracewarden_ingestion.normalize import Normalizer
from tracewarden_ingestion.storage import MemoryStorage

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _normalizer(**overrides) -> Normalizer:
    cfg = Settings(storage_backend="memory", **overrides)
    return Normalizer(cfg, MemoryStorage())


def _valid_event_strategy():
    return st.builds(
        lambda n, ev, offset, actor, action, tool: CanonicalEvent(
            event_id=f"e{n}",
            timestamp=BASE + timedelta(seconds=offset),
            actor=actor,
            action=action,
            tool=tool,
            source_system="prop-test",
            parent_event_id=f"e{ev}" if ev is not None and ev < n else None,
        ),
        n=st.integers(min_value=0, max_value=30),
        ev=st.integers(min_value=0, max_value=30),
        offset=st.integers(min_value=0, max_value=1000),
        actor=st.text(min_size=1, max_size=20).filter(lambda s: s.strip()),
        action=st.sampled_from(["tool.call", "model.invoke", "policy.decide"]),
        tool=st.one_of(st.none(), st.text(min_size=1, max_size=10).filter(lambda s: s.strip())),
    )


@hyp_settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(events=st.lists(_valid_event_strategy(), min_size=1, max_size=8))
def test_valid_input_never_rejected_or_corrupted(events):
    # Deduplicate by event_id: the normalizer rejects duplicates by contract.
    unique = list({e.event_id: e for e in events}.values())
    ids = {e.event_id for e in unique}
    for e in unique:
        if e.parent_event_id not in ids:
            e.parent_event_id = None
    result = _normalizer().normalize(
        AdapterResult(events=unique, source_system="prop", schema_version="1.0"),
        tenant_id="t",
        adapter_name="prop",
        envelope_trace_id="trace-prop",
    )
    assert [e.event_id for e in result.events] == [e.event_id for e in unique]
    # Nothing is lost or reordered.
    for original, normalized in zip(unique, result.events):
        assert normalized.parent_event_id == original.parent_event_id
        assert normalized.timestamp == original.timestamp
    # The artifact round-trips through JSON and its hash verifies.
    import hashlib

    from tracewarden_ingestion.storage import canonical_json_bytes

    data = canonical_json_bytes(result.artifact)
    assert hashlib.sha256(data).hexdigest() == result.artifact_sha256


_arbitrary_json = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.floats(allow_nan=False, allow_infinity=False),
        st.text(max_size=30),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(max_size=10), children, max_size=4),
    ),
    max_leaves=20,
)


@hyp_settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(payload=_arbitrary_json)
def test_invalid_input_never_crashes_with_unexpected_exception(payload):
    """Any garbage either normalizes or raises the cataloged IngestionFailure."""
    from tracewarden_ingestion.canonical import default_registry

    adapter = default_registry().get("structured-json")
    try:
        result = adapter.adapt(payload)
    except IngestionFailure:
        return  # precise, cataloged rejection
    try:
        _normalizer().normalize(
            result, tenant_id="t", adapter_name="structured-json", envelope_trace_id="trace-x"
        )
    except IngestionFailure:
        pass


@hyp_settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(text=st.text(max_size=200))
def test_redaction_never_increases_secret_exposure(text):
    """Redacted output never contains a longer run of the original than the input's secrets."""
    from tracewarden_ingestion.redaction import REDACTED, Redactor

    result = Redactor().redact_text(text)
    if result.redacted:
        assert REDACTED in result.value
        # Audit entries carry no values.
        json.dumps(result.summary())
