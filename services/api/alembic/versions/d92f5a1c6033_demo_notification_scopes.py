"""grant notification scopes to demo credentials

Revision ID: d92f5a1c6033
Revises: c51e7a2b9044
Create Date: 2026-12-16

Credentials issued before the notifications scopes existed (notably the
shared judge-demo key) cannot read the inbox. Grant the two notification
scopes to credentials carrying the ``demo`` scope marker only; all other
credentials are untouched (they gain the scope on reissue).
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d92f5a1c6033"
down_revision: str | None = "c51e7a2b9044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_GRANT = ("notifications:read", "notifications:write")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("api_credentials"):
        return
    rows = bind.execute(sa.text("SELECT id, scopes FROM api_credentials")).fetchall()
    for cred_id, scopes_raw in rows:
        try:
            scopes = json.loads(scopes_raw) if isinstance(scopes_raw, str) else list(scopes_raw or [])
        except (TypeError, ValueError):
            continue
        if "demo" not in scopes:
            continue
        missing = [s for s in _GRANT if s not in scopes]
        if not missing:
            continue
        updated = sorted({*scopes, *missing})
        bind.execute(
            sa.text("UPDATE api_credentials SET scopes = :scopes WHERE id = :id"),
            {"scopes": json.dumps(updated), "id": cred_id},
        )


def downgrade() -> None:
    pass
