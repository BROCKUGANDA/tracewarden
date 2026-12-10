"""Agent registry: declared identity vs observed runtime behaviour."""

from __future__ import annotations

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from tracewarden_api.db import Base
from tracewarden_api.models.base import IdMixin, TenantScopedMixin, TimestampMixin


class Agent(IdMixin, TimestampMixin, TenantScopedMixin, Base):
    """A registered agent deployment.

    Declared metadata is self-asserted at registration time; it is never
    proof of runtime integrity. Observed tool use is derived from traces
    linked via ``traces.agent_id`` so declared-vs-observed discrepancies
    (e.g. an undeclared tool) can be computed from records.
    """

    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_agents_tenant_slug"),)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    framework: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    model_provider: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    model_version: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    environment_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="production")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="registered")
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    declared_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    declared_permissions: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
