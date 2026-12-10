"""Challenge validation: schema, structure, limits."""

from __future__ import annotations

import pytest

from conftest import make_challenge, make_event
from tracewarden_miner.errors import ChallengeValidationError, LimitExceeded
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.pipeline import validate_challenge


def test_valid_challenge_accepted(benign_events):
    validated = validate_challenge(make_challenge(benign_events), ResourceLimits())
    assert validated.challenge.challenge_id == "chal-1"
    assert len(validated.trace.events) == 3


def test_missing_required_field_rejected(benign_events):
    payload = make_challenge(benign_events)
    del payload["nonce"]
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(payload, ResourceLimits())
    assert exc.value.issues


def test_nonce_too_short_rejected(benign_events):
    with pytest.raises(ChallengeValidationError):
        validate_challenge(make_challenge(benign_events, nonce="short"), ResourceLimits())


def test_unsupported_protocol_version_rejected(benign_events):
    with pytest.raises(ChallengeValidationError, match="protocol_version"):
        validate_challenge(make_challenge(benign_events, protocol_version="2.0.0"), ResourceLimits())


def test_unsupported_schema_version_flagged(benign_events):
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(make_challenge(benign_events, schema_version="9.0.0"), ResourceLimits())
    assert any(i.code == "unsupported_schema_version" for i in exc.value.issues)


def test_dangling_parent_rejected():
    events = [make_event("e1"), make_event("e2", parent="missing", offset_s=1)]
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(make_challenge(events), ResourceLimits())
    assert any(i.code == "invalid_parent" for i in exc.value.issues)


def test_duplicate_event_ids_rejected():
    events = [make_event("e1"), make_event("e1", offset_s=1)]
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(make_challenge(events), ResourceLimits())
    assert any(i.code == "duplicate_event_id" for i in exc.value.issues)


def test_parent_cycle_rejected():
    events = [
        make_event("e1", parent="e2"),
        make_event("e2", parent="e1", offset_s=1),
    ]
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(make_challenge(events), ResourceLimits())
    assert any(i.code == "cycle" for i in exc.value.issues)


def test_event_from_other_trace_rejected():
    events = [make_event("e1", trace_id="other-trace")]
    with pytest.raises(ChallengeValidationError) as exc:
        validate_challenge(make_challenge(events), ResourceLimits())
    assert any(i.code == "malformed_event" for i in exc.value.issues)


def test_deadline_limit_enforced(benign_events):
    with pytest.raises(LimitExceeded):
        validate_challenge(
            make_challenge(benign_events, deadline_ms=3_600_000),
            ResourceLimits(max_deadline_ms=60_000),
        )


def test_event_count_limit_enforced():
    events = [make_event(f"e{i}", offset_s=i) for i in range(5)]
    with pytest.raises(LimitExceeded):
        validate_challenge(make_challenge(events), ResourceLimits(max_events_per_trace=4))


def test_string_field_limit_enforced_for_nested_event_values(benign_events):
    benign_events[1]["resource"] = "x" * 65
    with pytest.raises(LimitExceeded, match="string field length"):
        validate_challenge(
            make_challenge(benign_events),
            ResourceLimits(max_string_field_chars=64),
        )
