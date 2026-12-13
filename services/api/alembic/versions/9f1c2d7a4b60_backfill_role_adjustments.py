"""backfill role adjustments into older plan versions

Revision ID: 9f1c2d7a4b60
Revises: 3b8e5f0c9d71
Create Date: 2026-12-13

Role adjustments are access control, not billing terms, but subscriptions are
pinned to the plan version they were sold under. Copy the active version's
adjustments into older versions of the same plan so existing tenants see them
without a plan change. Billing fields are untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "9f1c2d7a4b60"
down_revision: str | None = "3b8e5f0c9d71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BACKFILL = (
    "UPDATE subscription_plans SET role_adjustments = ("
    " SELECT active.role_adjustments FROM subscription_plans AS active"
    " WHERE active.slug = subscription_plans.slug AND active.is_active"
    " LIMIT 1)"
    # Postgres json has no equality operator, so compare as text (SQLite
    # stores json as text and accepts the same cast).
    " WHERE CAST(role_adjustments AS text) = '{}'"
    " AND EXISTS (SELECT 1 FROM subscription_plans AS active"
    "  WHERE active.slug = subscription_plans.slug AND active.is_active)"
)


def upgrade() -> None:
    op.execute(_BACKFILL)


def downgrade() -> None:
    # Data backfill only: nothing to undo without risking newer adjustments.
    pass
