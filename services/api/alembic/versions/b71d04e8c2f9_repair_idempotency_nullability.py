"""repair trace_ingestion_idempotency nullability drift

Revision ID: b71d04e8c2f9
Revises: f3a9c1e27b45
Create Date: 2026-12-16

Follow-up to f3a9c1e27b45: the drifted live table also carries NOT NULL
constraints the model does not have (``trace_record_id`` is nullable in
the model because pending reservations insert before the trace exists).
Relax every model-nullable column that is currently NOT NULL.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b71d04e8c2f9"
down_revision: str | None = "f3a9c1e27b45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Columns the model declares nullable (see models/traces.py).
_NULLABLE_COLUMNS = (
    "lease_token",
    "lease_until",
    "last_error",
    "trace_record_id",
    "normalization_metadata",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("trace_ingestion_idempotency"):
        return
    existing = {c["name"]: c for c in inspector.get_columns("trace_ingestion_idempotency")}
    to_relax = [
        name
        for name in _NULLABLE_COLUMNS
        if name in existing and not existing[name]["nullable"]
    ]
    if not to_relax:
        return
    dialect = bind.dialect.name
    if dialect == "postgresql":
        for name in to_relax:
            op.execute(
                f'ALTER TABLE trace_ingestion_idempotency ALTER COLUMN "{name}" DROP NOT NULL'
            )
    else:
        with op.batch_alter_table("trace_ingestion_idempotency") as batch_op:
            for name in to_relax:
                batch_op.alter_column(name, nullable=True)


def downgrade() -> None:
    pass
