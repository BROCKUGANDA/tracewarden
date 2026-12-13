"""index usage_records by tenant and time for period aggregation

Revision ID: 7d24a9c1e5f3
Revises: e13b7c3d9a02
Create Date: 2026-12-13
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "7d24a9c1e5f3"
down_revision: str | None = "e13b7c3d9a02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Entitlement checks aggregate usage by tenant over an occurred_at range;
    # the existing (tenant_id, metric, occurred_at) index cannot serve the
    # range because metric is not constrained.
    op.create_index(
        "ix_usage_tenant_time", "usage_records", ["tenant_id", "occurred_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_usage_tenant_time", table_name="usage_records")
