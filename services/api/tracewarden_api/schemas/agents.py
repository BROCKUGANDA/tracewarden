"""Agent registry schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tracewarden_api.schemas.common import TimestampedModel


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=80, pattern="^[a-z0-9][a-z0-9-]*$")
    description: str = ""
    framework: str = Field(default="", max_length=80)
    model_provider: str = Field(default="", max_length=80)
    model_version: str = Field(default="", max_length=80)
    environment_kind: str = Field(default="production", max_length=32)
    project_id: str | None = None
    declared_tools: list[str] = Field(default_factory=list, max_length=200)
    declared_permissions: dict[str, Any] = Field(default_factory=dict)


class AgentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    framework: str | None = Field(default=None, max_length=80)
    model_provider: str | None = Field(default=None, max_length=80)
    model_version: str | None = Field(default=None, max_length=80)
    environment_kind: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=32)
    project_id: str | None = None
    declared_tools: list[str] | None = Field(default=None, max_length=200)
    declared_permissions: dict[str, Any] | None = None


class AgentOut(TimestampedModel):
    tenant_id: str
    name: str
    slug: str
    description: str
    framework: str
    model_provider: str
    model_version: str
    environment_kind: str
    status: str
    project_id: str | None
    declared_tools: list[str]
    declared_permissions: dict[str, Any]
    # Derived from linked traces; never self-declared.
    trace_count: int = 0
    observed_tools: list[str] = Field(default_factory=list)
    undeclared_tools: list[str] = Field(default_factory=list)
    registered_at: datetime | None = None
