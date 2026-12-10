"""persist encrypted webhook secrets and delivery leases

Revision ID: d43f1b82cafe
Revises: a7c31d94e520
Create Date: 2026-12-10 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d43f1b82cafe"
down_revision: str | None = "a7c31d94e520"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "webhook_endpoints",
        sa.Column("secret_ciphertext", sa.Text(), nullable=True),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_webhook_deliveries_claim",
        "webhook_deliveries",
        ["status", "next_attempt_at", "lease_until"],
    )


def downgrade() -> None:
    op.drop_index("ix_webhook_deliveries_claim", table_name="webhook_deliveries")
    op.drop_column("webhook_deliveries", "lease_until")
    op.drop_column("webhook_endpoints", "secret_ciphertext")
