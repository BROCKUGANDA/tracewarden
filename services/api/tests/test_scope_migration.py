from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import sqlalchemy as sa


def test_legacy_empty_scopes_are_backfilled_and_explicit_scopes_preserved(monkeypatch):
    migration_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "f6a4d3b2c1e0_backfill_legacy_api_scopes.py"
    )
    spec = importlib.util.spec_from_file_location("scope_migration", migration_path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    credentials = sa.Table(
        "api_credentials",
        metadata,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("scopes", sa.JSON(), nullable=True),
    )
    metadata.create_all(engine)
    expected = ["traces:read", "findings:read"]

    with engine.begin() as connection:
        connection.execute(
            credentials.insert(),
            [
                {"id": "empty", "scopes": []},
                {"id": "null", "scopes": None},
                {"id": "explicit", "scopes": ["audit:read"]},
            ],
        )
        monkeypatch.setattr(migration, "op", SimpleNamespace(get_bind=lambda: connection))
        migration.upgrade()
        rows = dict(connection.execute(sa.select(credentials.c.id, credentials.c.scopes)).all())

    assert rows == {
        "empty": expected,
        "null": expected,
        "explicit": ["audit:read"],
    }
