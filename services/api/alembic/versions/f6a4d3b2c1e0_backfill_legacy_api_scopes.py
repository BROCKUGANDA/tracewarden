"""backfill legacy unrestricted API credentials with read-only scopes

Revision ID: f6a4d3b2c1e0
Revises: d43f1b82cafe
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a4d3b2c1e0"
down_revision: str | None = "d43f1b82cafe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    credentials = sa.table(
        "api_credentials",
        sa.column("id", sa.String()),
        sa.column("scopes", sa.JSON()),
    )
    rows = bind.execute(sa.select(credentials.c.id, credentials.c.scopes)).all()
    for credential_id, scopes in rows:
        if not scopes:
            bind.execute(
                credentials.update()
                .where(credentials.c.id == credential_id)
                .values(scopes=["traces:read", "findings:read"])
            )


def downgrade() -> None:
    # Explicit read scopes cannot safely be distinguished from migrated legacy
    # credentials, so downgrade deliberately preserves the least-privilege data.
    pass
