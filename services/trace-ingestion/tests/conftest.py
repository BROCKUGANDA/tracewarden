"""Shared fixtures."""

from __future__ import annotations

import pytest

from tracewarden_ingestion.config import Settings
from tracewarden_ingestion.service import IngestionService
from tracewarden_ingestion.storage import MemoryStorage


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        storage_backend="memory",
        storage_root=tmp_path / "storage",
        rate_limit_per_minute=10_000,
        rate_limit_burst=10_000,
    )


@pytest.fixture()
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.fixture()
def service(settings, storage) -> IngestionService:
    return IngestionService(settings, storage=storage)


@pytest.fixture()
def client(service, settings, storage):
    from fastapi.testclient import TestClient

    from tracewarden_ingestion.api.app import create_app

    app = create_app(settings, service=service)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def structured_payload(*events, trace_id="t-1", source_system="unit-test", schema=None):
    document = {
        "trace_id": trace_id,
        "source_system": source_system,
        "events": list(events),
    }
    if schema:
        document["schema"] = schema
    return document


def event(event_id="e1", **overrides):
    base = {
        "event_id": event_id,
        "timestamp": "2026-01-01T00:00:00Z",
        "actor": "planner",
        "action": "tool.call",
    }
    base.update(overrides)
    return base
