"""repair trace_ingestion_idempotency drift (missing columns on live DBs)

Revision ID: f3a9c1e27b45
Revises: e8a2f41c9d07
Create Date: 2026-12-16

The live Render database has a ``trace_ingestion_idempotency`` table created
before migration b65a0e3c9f21 (adapter endpoints returned
``column ...status does not exist`` despite the Alembic stamp being at head).
This corrective migration adds any missing model columns idempotently, so
both migrated and drifted databases converge on the model shape.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a9c1e27b45"
down_revision: str | None = "e8a2f41c9d07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = {
    "idempotency_key": sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    "request_fingerprint": sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
    "status": sa.Column("status", sa.String(length=16), nullable=True),
    "lease_token": sa.Column("lease_token", sa.String(length=64), nullable=True),
    "lease_until": sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    "last_error": sa.Column("last_error", sa.String(length=256), nullable=True),
    "trace_record_id": sa.Column("trace_record_id", sa.String(length=36), nullable=True),
    "normalization_metadata": sa.Column("normalization_metadata", sa.JSON(), nullable=True),
}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("trace_ingestion_idempotency"):
        return
    existing = {c["name"] for c in inspector.get_columns("trace_ingestion_idempotency")}
    missing = {name: col for name, col in _COLUMNS.items() if name not in existing}
    if missing:
        with op.batch_alter_table("trace_ingestion_idempotency") as batch_op:
            for col in missing.values():
                batch_op.add_column(col)
    # Backfill NOT NULL semantics for status rows created without it.
    if "status" in missing or "status" in existing:
        op.execute(
            "UPDATE trace_ingestion_idempotency SET status = 'pending' WHERE status IS NULL"
        )


def downgrade() -> None:
    # Corrective only: never drop columns that production data may rely on.
    pass
