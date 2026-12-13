"""role-differentiated plan adjustments on subscription_plans

Revision ID: 3b8e5f0c9d71
Revises: 7d24a9c1e5f3
Create Date: 2026-12-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3b8e5f0c9d71"
down_revision: str | None = "7d24a9c1e5f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subscription_plans",
        sa.Column("role_adjustments", sa.JSON(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("subscription_plans", "role_adjustments")
