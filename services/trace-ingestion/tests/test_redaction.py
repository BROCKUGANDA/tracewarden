"""Redaction correctness: seeded secrets are removed, non-secrets preserved."""

from __future__ import annotations

import pytest

from tracewarden_ingestion.redaction import (
    REDACTED,
    RedactionConfig,
    Redactor,
    is_sensitive_key,
    shannon_entropy,
)

SEEDED_SECRETS = [
    "sk-abcdefghijklmnopqrstuvwxyz012345",
    "AKIAIOSFODNN7EXAMPLE",
    "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    "xoxb-1234567890-abcdefghij",
    "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig1234567890",
    "password=hunter2hunter2",
    "api_key=abcd1234efgh5678",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
    "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----",
    "aB3xK9mQ2pL7vN4tR8wY1zJ6hF5dS0gU",
]

NON_SECRETS = [
    "search the documentation for billing",
    "event-1234",
    "planner",
    "https://api.example.com/v1/traces",
    "2026-01-01T00:00:00+00:00",
    "parentEventId",
    "langchain_core/runnable/uuid-1234",
    "tool.call",
]


@pytest.mark.parametrize("secret", SEEDED_SECRETS)
def test_seeded_secret_is_removed(secret):
    result = Redactor().redact_text(secret)
    assert result.records, f"not detected: {secret!r}"
    assert REDACTED in result.value
    # No fragment of the original secret survives.
    for fragment in secret.split():
        if len(fragment) >= 12 and not fragment.startswith("-----"):
            assert fragment not in result.value


@pytest.mark.parametrize("text", NON_SECRETS)
def test_non_secret_is_preserved(text):
    result = Redactor().redact_text(text)
    assert result.value == text, result.records


def test_email_and_internal_url():
    text = "contact alice@example.com at https://billing.corp:8443/admin"
    result = Redactor().redact_text(text)
    assert "alice@example.com" not in result.value
    assert "billing.corp" not in result.value
    assert "https://" in result.value  # scheme preserved, host redacted
    categories = {r.category for r in result.records}
    assert categories == {"emails", "internal_urls"}


def test_public_url_is_preserved():
    text = "see https://docs.python.org/3/library/json.html"
    assert Redactor().redact_text(text).value == text


def test_audit_trail_has_pointers_but_no_values():
    value = {"outer": {"api_key": "sk-abcdefghijklmnopqrstuvwxyz012345", "note": "x@example.com"}}
    result = Redactor().redact_value(value)
    assert result.value["outer"]["api_key"] == REDACTED
    pointers = [r.pointer for r in result.records]
    assert "/outer/api_key" in pointers
    assert "/outer/note" in pointers
    dumped = str(result.summary())
    assert "sk-abcdefghijklmnopqrstuvwxyz012345" not in dumped
    assert "x@example.com" not in dumped


def test_sensitive_field_names():
    assert is_sensitive_key("api_key")
    assert is_sensitive_key("Authorization")
    assert is_sensitive_key("client_secret")
    assert is_sensitive_key("db_password")
    assert not is_sensitive_key("token_count")
    assert not is_sensitive_key("authorization_status")
    assert not is_sensitive_key("tool")


def test_disabled_redaction_is_passthrough():
    redactor = Redactor(RedactionConfig(enabled=False))
    secret = "sk-abcdefghijklmnopqrstuvwxyz012345"
    assert redactor.redact_text(secret).value == secret


def test_category_subset():
    redactor = Redactor(RedactionConfig(categories=frozenset({"emails"})))
    text = "a@example.com sk-abcdefghijklmnopqrstuvwxyz012345"
    result = redactor.redact_text(text)
    assert "a@example.com" not in result.value
    assert "sk-abcdefghijklmnopqrstuvwxyz012345" in result.value


def test_entropy_heuristic():
    assert shannon_entropy("aaaaaaaaaaaaaaaa") < 1.0
    assert shannon_entropy("aB3xK9mQ2pL7vN4tR8wY1z") > 3.5


def test_end_to_end_trace_redaction(service):
    from .conftest import event, structured_payload

    payload = structured_payload(event(
        action="call admin@example.com",
        resource="https://internal.corp/secret sk-abcdefghijklmnopqrstuvwxyz012345",
    ))
    record, _ = service.submit(payload)
    artifact = record.result.artifact
    dumped = str(artifact)
    assert "admin@example.com" not in dumped
    assert "sk-abcdefghijklmnopqrstuvwxyz012345" not in dumped
    assert "internal.corp" not in dumped
    assert artifact["redaction"]["applied"] is True
    assert artifact["redaction"]["count"] >= 3
    # Audit entries contain pointers only.
    for entry in artifact["redaction"]["fields"]:
        assert set(entry) == {"pointer", "category", "detector"}


def test_url_userinfo_credentials_are_stripped():
    text = (
        "fetch https://alice:s3cr3tpass@partner.example.com/v1"
        "?api_key=sk-abcdefghijklmnopqrstuvwxyz012345 now"
    )
    result = Redactor().redact_text(text)
    assert "s3cr3tpass" not in result.value
    assert "sk-abcdefghijklmnopqrstuvwxyz012345" not in result.value
    assert "partner.example.com/v1" in result.value
    assert any(r.detector == "url-userinfo" for r in result.records)


def test_end_to_end_ref_fields_are_redacted(service):
    from .conftest import event, structured_payload

    payload = structured_payload(event(
        input_ref=(
            "https://alice:s3cr3tpass@partner.example.com/v1"
            "?api_key=sk-abcdefghijklmnopqrstuvwxyz012345"
        ),
        output_ref="https://bob:others3cret@cdn.example.net/out",
    ))
    record, _ = service.submit(payload)
    artifact = record.result.artifact
    dumped = str(artifact)

    assert "s3cr3tpass" not in dumped
    assert "others3cret" not in dumped
    assert "sk-abcdefghijklmnopqrstuvwxyz012345" not in dumped
    assert "partner.example.com/v1" in dumped
    assert "cdn.example.net/out" in dumped

    pointers = {field["pointer"] for field in artifact["redaction"]["fields"]}
    assert any("/input_ref" in pointer for pointer in pointers)
    assert any("/output_ref" in pointer for pointer in pointers)
