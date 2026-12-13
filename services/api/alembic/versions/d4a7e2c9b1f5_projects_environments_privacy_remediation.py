"""projects, environments, privacy settings and remediation records

Revision ID: d4a7e2c9b1f5
Revises: 9f1c2d7a4b60
Create Date: 2026-12-13

The projects, environments and remediation_plans tables already exist. This
migration makes environment project membership optional, lets remediation
plans reference an incident and carry a JSON detail, and adds the tenant-scoped
privacy settings, replay and verification tables.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4a7e2c9b1f5"
down_revision: str | None = "9f1c2d7a4b60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "privacy_settings",
        sa.Column("data_retention_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("training_opt_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("region", sa.String(length=32), nullable=False, server_default="us-east-1"),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["organizations.id"],
            name="fk_privacy_settings_tenant_id_organizations", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_privacy_settings"),
        sa.UniqueConstraint("tenant_id", name="uq_privacy_settings_tenant"),
    )
    op.create_index(
        "ix_privacy_settings_tenant_id", "privacy_settings", ["tenant_id"], unique=False
    )

    op.create_table(
        "replay_records",
        sa.Column("finding_id", sa.String(length=36), nullable=True),
        sa.Column("incident_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["finding_id"], ["findings.id"],
            name="fk_replay_records_finding_id_findings", ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"],
            name="fk_replay_records_incident_id_incidents", ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["organizations.id"],
            name="fk_replay_records_tenant_id_organizations", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_replay_records"),
    )
    op.create_index("ix_replay_records_tenant_id", "replay_records", ["tenant_id"], unique=False)
    op.create_index("ix_replay_records_finding_id", "replay_records", ["finding_id"], unique=False)
    op.create_index(
        "ix_replay_records_incident_id", "replay_records", ["incident_id"], unique=False
    )

    op.create_table(
        "verification_records",
        sa.Column("finding_id", sa.String(length=36), nullable=True),
        sa.Column("incident_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["finding_id"], ["findings.id"],
            name="fk_verification_records_finding_id_findings", ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"],
            name="fk_verification_records_incident_id_incidents", ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["organizations.id"],
            name="fk_verification_records_tenant_id_organizations", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verification_records"),
    )
    op.create_index(
        "ix_verification_records_tenant_id", "verification_records", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_verification_records_finding_id", "verification_records", ["finding_id"], unique=False
    )
    op.create_index(
        "ix_verification_records_incident_id", "verification_records", ["incident_id"], unique=False
    )

    # Environments may now stand alone instead of belonging to a project.
    with op.batch_alter_table("environments") as batch_op:
        batch_op.alter_column(
            "project_id", existing_type=sa.String(length=36), nullable=True
        )

    # Remediation plans can reference an incident and carry structured detail.
    with op.batch_alter_table("remediation_plans") as batch_op:
        batch_op.alter_column(
            "finding_id", existing_type=sa.String(length=36), nullable=True
        )
        batch_op.add_column(sa.Column("incident_id", sa.String(length=36), nullable=True))
        batch_op.add_column(
            sa.Column("detail", sa.JSON(), nullable=False, server_default=sa.text("'{}'"))
        )
        batch_op.create_foreign_key(
            "fk_remediation_plans_incident_id_incidents",
            "incidents",
            ["incident_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_remediation_plans_incident_id", ["incident_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("remediation_plans") as batch_op:
        batch_op.drop_index("ix_remediation_plans_incident_id")
        batch_op.drop_constraint(
            "fk_remediation_plans_incident_id_incidents", type_="foreignkey"
        )
        batch_op.drop_column("detail")
        batch_op.drop_column("incident_id")
        batch_op.alter_column(
            "finding_id", existing_type=sa.String(length=36), nullable=False
        )

    with op.batch_alter_table("environments") as batch_op:
        batch_op.alter_column(
            "project_id", existing_type=sa.String(length=36), nullable=False
        )

    op.drop_index("ix_verification_records_incident_id", table_name="verification_records")
    op.drop_index("ix_verification_records_finding_id", table_name="verification_records")
    op.drop_index("ix_verification_records_tenant_id", table_name="verification_records")
    op.drop_table("verification_records")

    op.drop_index("ix_replay_records_incident_id", table_name="replay_records")
    op.drop_index("ix_replay_records_finding_id", table_name="replay_records")
    op.drop_index("ix_replay_records_tenant_id", table_name="replay_records")
    op.drop_table("replay_records")

    op.drop_index("ix_privacy_settings_tenant_id", table_name="privacy_settings")
    op.drop_table("privacy_settings")
