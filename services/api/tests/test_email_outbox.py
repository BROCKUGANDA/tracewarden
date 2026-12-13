from __future__ import annotations

from datetime import UTC, datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import threading
from typing import Any
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from tracewarden_api.config import Settings
from tracewarden_api.models import (
    Base,
    EmailOutbox,
    Membership,
    NotificationPreference,
    Organization,
    Role,
    User,
)
from tracewarden_api.services import email
from tracewarden_api.services.email_outbox import EmailDeliveryError, process_due_emails

@pytest.fixture
def email_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'email-outbox.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        tenant = Organization(name="Outbox Test", slug="outbox-test")
        session.add(tenant)
        session.commit()
        tenant_id = tenant.id
    yield factory, tenant_id
    engine.dispose()


def _settings(**overrides: Any) -> Settings:
    values = {
        "_env_file": None,
        "environment": "test",
        "resend_api_key": "re_test_key",
        "email_from": "TRACEWARDEN <noreply@tracewarden.test>",
        "owner_notify_email": "owner@tracewarden.test",
    }
    values.update(overrides)
    return Settings(**values)


def _available_at(factory) -> datetime:
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        value = row.available_at
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class FakeTransport:
    def __init__(self, *, failures: int = 0):
        self.failures = failures
        self.calls: list[tuple[dict[str, Any], str]] = []

    def send(self, payload: dict[str, Any], idempotency_key: str) -> str:
        self.calls.append((payload, idempotency_key))
        if self.failures:
            self.failures -= 1
            raise EmailDeliveryError("provider unavailable", retryable=True)
        return f"email-{len(self.calls)}"


def _create_member(session, tenant_id: str) -> User:
    user = User(email="member@acme.test")
    role = session.scalar(select(Role).where(Role.slug == "analyst"))
    if role is None:
        role = Role(slug="analyst", name="Analyst", description="", rank=1)
        session.add(role)
        session.flush()
    session.add(user)
    session.flush()
    session.add(Membership(tenant_id=tenant_id, user_id=user.id, role_id=role.id))
    session.flush()
    return user


def test_email_is_queued_in_the_domain_transaction_and_deduplicated(
    email_db, monkeypatch
):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        queued = email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-1", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-1:paid",
        )
        queued_again = email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-1", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-1:paid",
        )
        assert queued == 1
        assert queued_again == 0
        session.commit()

    with factory() as session:
        rows = session.scalars(select(EmailOutbox)).all()
        assert len(rows) == 1
        assert rows[0].status == "pending"
        assert rows[0].recipient == "billing@acme.test"
        assert rows[0].tenant_id == tenant_id


def test_optional_email_preference_is_applied_before_queueing(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        user = _create_member(session, tenant_id)
        session.add(
            NotificationPreference(
                tenant_id=tenant_id,
                user_id=user.id,
                event_type="account_access",
                email_enabled=False,
            )
        )
        session.flush()

        queued = email.queue_email(
            session,
            "member_invited",
            [user.email],
            {"organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="member-invite:user-1",
        )

        assert queued == 0
        assert session.scalar(select(EmailOutbox.id)) is None


def test_worker_rechecks_optional_preference_before_delivery(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        user = _create_member(session, tenant_id)
        email.queue_email(
            session,
            "member_invited",
            [user.email],
            {"organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="member-invite:queued-before-opt-out",
        )
        session.commit()
        session.add(
            NotificationPreference(
                tenant_id=tenant_id,
                user_id=user.id,
                event_type="account_access",
                email_enabled=False,
            )
        )
        session.commit()

    transport = FakeTransport()
    processed = process_due_emails(
        factory,
        transport=transport,
        now=_available_at(factory) + timedelta(seconds=1),
    )

    assert processed == 1
    assert transport.calls == []
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "suppressed"
        assert row.html_body == ""
        assert row.text_body == ""


def test_owner_notice_drops_customer_payload_fields(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        queued = email.owner_notify(
            session,
            "access_request_received",
            {
                "organization_name": "Acme",
                "contact_email": "private@acme.test",
                "intended_use": "sensitive customer explanation",
                "api_key": "twk_live_secret_value",
                "requester": {
                    "contact_email": "nested@acme.test",
                    "intended_use": "nested private explanation",
                    "note": "reply to nested@acme.test with twk_live_nested_secret",
                },
                "request_id": "request-1",
            },
            idempotency_key="access-request:request-1:owner",
        )
        session.commit()
        assert queued == 1
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.tenant_id is None
        assert "Acme" in row.text_body
        assert "private@acme.test" not in row.html_body + row.text_body
        assert "sensitive customer explanation" not in row.html_body + row.text_body
        assert "twk_live_secret_value" not in row.html_body + row.text_body
        assert "nested@acme.test" not in row.html_body + row.text_body
        assert "nested private explanation" not in row.html_body + row.text_body
        assert "twk_live_nested_secret" not in row.html_body + row.text_body


def test_worker_retries_transient_failure_then_marks_delivery(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-2", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-2:paid",
        )
        session.commit()

    transport = FakeTransport(failures=1)
    first_due = _available_at(factory) + timedelta(seconds=1)
    failed = process_due_emails(
        factory,
        transport=transport,
        now=first_due,
        retry_delay=lambda _attempt: 5,
    )
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "pending"
        assert row.attempt_count == 1
        assert 4 <= (row.available_at.replace(tzinfo=UTC) - first_due).total_seconds() <= 6
        assert row.last_error == "provider unavailable"
    assert failed == 1

    retry_due = _available_at(factory) + timedelta(seconds=1)
    delivered = process_due_emails(
        factory,
        transport=transport,
        now=retry_due,
        retry_delay=lambda _attempt: 5,
    )
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "delivered"
        assert row.attempt_count == 2
        assert row.provider_email_id == "email-2"
        assert row.html_body == ""
        assert row.text_body == ""
    assert delivered == 1
    assert len(transport.calls) == 2
    assert transport.calls[0][1] == transport.calls[1][1]
    assert "bcc" not in transport.calls[0][0]


def test_worker_dead_letters_after_bounded_attempts(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-3", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-3:paid",
        )
        session.commit()

    transport = FakeTransport(failures=3)
    for _attempt in range(2):
        due = _available_at(factory) + timedelta(seconds=1)
        process_due_emails(
            factory,
            transport=transport,
            now=due,
            max_attempts=2,
            retry_delay=lambda _attempt: 0,
        )
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "dead_lettered"
        assert row.attempt_count == 2


def test_worker_lease_prevents_concurrent_duplicate_delivery(email_db, monkeypatch):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-RACE", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-RACE:paid",
        )
        session.commit()

    first_send_started = threading.Event()
    release_first_send = threading.Event()

    class BlockingTransport:
        def __init__(self):
            self.calls = []

        def send(self, payload, idempotency_key):
            self.calls.append((payload, idempotency_key))
            first_send_started.set()
            assert release_first_send.wait(timeout=2)
            return "email-race"

    transport = BlockingTransport()
    due = _available_at(factory) + timedelta(seconds=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(
            process_due_emails, factory, transport=transport, now=due
        )
        assert first_send_started.wait(timeout=1)
        try:
            concurrent = process_due_emails(factory, transport=transport, now=due)
        finally:
            release_first_send.set()
        first_processed = first.result(timeout=2)

    assert concurrent == 0
    assert first_processed == 1
    assert len(transport.calls) == 1


@pytest.mark.parametrize("stale_outcome", ["success", "failure"])
def test_expired_worker_cannot_overwrite_a_newer_claim(
    email_db, monkeypatch, stale_outcome
):
    factory, tenant_id = email_db
    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    with factory() as session:
        email.queue_email(
            session,
            "invoice_paid",
            ["billing@acme.test"],
            {"invoice_number": "INV-FENCE", "organization_name": "Acme"},
            tenant_id=tenant_id,
            idempotency_key="invoice:INV-FENCE:paid",
        )
        session.commit()

    first_send_started = threading.Event()
    release_first_send = threading.Event()

    class StaleTransport:
        def __init__(self):
            self.calls = 0

        def send(self, payload, idempotency_key):
            self.calls += 1
            if self.calls == 1:
                first_send_started.set()
                assert release_first_send.wait(timeout=2)
                if stale_outcome == "failure":
                    raise EmailDeliveryError("stale failure", retryable=True)
                return "stale-email"
            return "fresh-email"

    transport = StaleTransport()
    first_due = _available_at(factory) + timedelta(seconds=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(
            process_due_emails,
            factory,
            transport=transport,
            now=first_due,
            lease_seconds=1,
        )
        assert first_send_started.wait(timeout=1)
        with factory() as session:
            row = session.scalar(select(EmailOutbox))
            assert row is not None
            row.lease_until = first_due - timedelta(seconds=1)
            session.commit()
        second_due = first_due + timedelta(seconds=1)
        second_processed = process_due_emails(
            factory,
            transport=transport,
            now=second_due,
            lease_seconds=1,
        )
        release_first_send.set()
        first_processed = first.result(timeout=2)

    assert second_processed == first_processed == 1
    with factory() as session:
        row = session.scalar(select(EmailOutbox))
        assert row is not None
        assert row.status == "delivered"
        assert row.provider_email_id == "fresh-email"
        assert row.attempt_count == 2
        assert row.last_error is None


def test_production_email_cannot_bypass_transactional_outbox(monkeypatch):
    monkeypatch.setattr(
        email,
        "get_settings",
        lambda: SimpleNamespace(environment="production"),
    )

    with pytest.raises(RuntimeError, match="database-backed outbox"):
        email.send_async("invoice_paid", ["billing@acme.test"], {})