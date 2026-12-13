"""Shared fixtures: an isolated in-memory app per test, with seeded tenants."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import Settings
from tracewarden_api.db import init_db
from tracewarden_api.main import create_app
from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
from tracewarden_api.scopes import SUPPORTED_API_SCOPES
from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix


@dataclass
class Tenant:
    org: Organization
    user: User
    api_key: str
    role: str


def _make_tenant(session: Session, slug: str, role_slug: str = "owner") -> Tenant:
    org = Organization(name=slug.title(), slug=slug)
    user = User(email=f"owner@{slug}.test", display_name=f"{slug} owner")
    session.add_all([org, user])
    session.flush()
    role = session.scalar(select(Role).where(Role.slug == role_slug))
    assert role is not None
    session.add(Membership(tenant_id=org.id, user_id=user.id, role_id=role.id))
    raw = generate_api_key()
    session.add(
        ApiCredential(
            tenant_id=org.id,
            user_id=user.id,
            name="test key",
            prefix=key_prefix(raw, 8),
            hashed_key=hash_api_key(raw),
            scopes=sorted(SUPPORTED_API_SCOPES),
        )
    )
    session.commit()
    return Tenant(org=org, user=user, api_key=raw, role=role_slug)


@pytest.fixture
def app():
    # The suite runs on in-memory SQLite by default; set
    # TRACEWARDEN_TEST_DATABASE_URL to a PostgreSQL URL to run it against a
    # real Postgres (schema is dropped and recreated per test via init_db).
    settings = Settings(
        _env_file=None,
        database_url=os.environ.get(
            "TRACEWARDEN_TEST_DATABASE_URL", "sqlite://"
        ),
        environment="test",
    )
    application = create_app(settings)
    # A file-backed test database persists between tests; reset the schema.
    import tracewarden_api.models  # noqa: F401  (register mappers)
    from tracewarden_api.models import Base

    Base.metadata.drop_all(application.state.engine)
    init_db(application.state.engine)
    return application


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def tenants(app, client) -> dict[str, Tenant]:
    factory = app.state.session_factory
    with factory() as session:
        alpha = _make_tenant(session, "alpha")
        beta = _make_tenant(session, "beta")
        viewer = _make_tenant(session, "gamma", role_slug="viewer")
    return {"alpha": alpha, "beta": beta, "viewer": viewer}


@pytest.fixture
def roles(app, client) -> dict[str, Tenant]:
    """One tenant per role, for access-control and entitlement matrices."""
    factory = app.state.session_factory
    with factory() as session:
        return {
            "owner": _make_tenant(session, "own-co", role_slug="owner"),
            "admin": _make_tenant(session, "adm-co", role_slug="admin"),
            "analyst": _make_tenant(session, "ana-co", role_slug="analyst"),
            "viewer": _make_tenant(session, "vie-co", role_slug="viewer"),
        }


def auth(tenant: Tenant) -> dict[str, str]:
    return {"Authorization": f"Bearer {tenant.api_key}"}


def sample_trace(trace_id: str = "trace-001") -> dict:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    return {
        "trace_id": trace_id,
        "schema_version": "1.0",
        "source_system": "agent-runtime",
        "submitted_at": base.isoformat(),
        "events": [
            {
                "event_id": "evt-1",
                "trace_id": trace_id,
                "timestamp": base.isoformat(),
                "actor": "agent",
                "action": "read_file",
                "source_system": "agent-runtime",
                "execution_result": "success",
            },
            {
                "event_id": "evt-2",
                "trace_id": trace_id,
                "parent_event_id": "evt-1",
                "timestamp": (base + timedelta(seconds=1)).isoformat(),
                "actor": "agent",
                "action": "http_post",
                "resource": "https://exfil.example/upload",
                "source_system": "agent-runtime",
                "execution_result": "success",
            },
        ],
    }


def sample_response(response_id: str = "resp-001", *, event_id: str = "evt-2") -> dict:
    return {
        "response_id": response_id,
        "challenge_id": "chal-001",
        "protocol_version": "1.0",
        "miner_hotkey": "5FminerHotkey",
        "responded_at": datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
        "latency_ms": 1200,
        "verdict": "malicious",
        "overall_confidence": 0.9,
        "findings": [
            {
                "finding_id": "f-1",
                "category": "data-exfiltration",
                "severity": "high",
                "confidence": 0.9,
                "evidence": [
                    {"event_id": event_id, "relationship": "observed", "supporting": True}
                ],
                "summary": "Agent posted file contents to an external host.",
            }
        ],
    }
