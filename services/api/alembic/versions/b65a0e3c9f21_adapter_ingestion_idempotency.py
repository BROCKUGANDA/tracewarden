"""persist tenant-scoped adapter ingestion idempotency

Revision ID: b65a0e3c9f21
Revises: f6a4d3b2c1e0
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b65a0e3c9f21"
down_revision: str | None = "f6a4d3b2c1e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trace_ingestion_idempotency",
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=256), nullable=True),
        sa.Column("trace_record_id", sa.String(length=36), nullable=True),
        sa.Column("normalization_metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["organizations.id"], name="fk_trace_ingestion_idempotency_tenant_id_organizations", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["trace_record_id"], ["traces.id"], name="fk_trace_ingestion_idempotency_trace_record_id_traces", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trace_ingestion_idempotency"),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_trace_ingestion_idempotency_status",
        ),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_trace_ingestion_idempotency_tenant_key"
        ),
    )
    op.create_index(
        "ix_trace_ingestion_idempotency_tenant_id",
        "trace_ingestion_idempotency",
        ["tenant_id"],
    )
    op.create_index(
        "ix_trace_ingestion_idempotency_trace_record_id",
        "trace_ingestion_idempotency",
        ["trace_record_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_trace_ingestion_idempotency_trace_record_id",
        table_name="trace_ingestion_idempotency",
    )
    op.drop_index(
        "ix_trace_ingestion_idempotency_tenant_id",
        table_name="trace_ingestion_idempotency",
    )
    op.drop_table("trace_ingestion_idempotency")