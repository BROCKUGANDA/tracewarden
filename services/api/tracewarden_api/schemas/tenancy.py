"""Tenancy-related request/response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from tracewarden_api.schemas.common import ORMModel, TimestampedModel
from tracewarden_api.scopes import ApiScope, DEFAULT_API_SCOPES


class OrganizationOut(TimestampedModel):
    name: str
    slug: str
    plan: str
    is_active: bool


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)


class RoleOut(BaseModel):
    """One role in the fixed catalog, with its membership count in this tenant."""

    slug: str
    name: str
    description: str
    rank: int
    members: int


class MemberOut(ORMModel):
    id: str
    user_id: str
    email: str
    display_name: str
    role: str
    status: str
    created_at: datetime


class MemberInvite(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = ""
    role: str = Field(default="viewer", pattern="^(viewer|analyst|admin)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern="^(viewer|analyst|admin|owner)$")


class ApiCredentialCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    scopes: list[ApiScope] = Field(
        default_factory=lambda: list(DEFAULT_API_SCOPES),
        min_length=1,
        max_length=len(ApiScope.__args__),
        description="Supported least-privilege scopes. Defaults to trace and finding read access.",
    )
    expires_at: datetime | None = None

    @field_validator("scopes")
    @classmethod
    def scopes_must_be_unique(cls, scopes: list[ApiScope]) -> list[ApiScope]:
        if len(scopes) != len(set(scopes)):
            raise ValueError("scopes must not contain duplicates")
        return scopes


class ApiCredentialOut(TimestampedModel):
    name: str
    prefix: str
    scopes: list[str]
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None


class ApiCredentialCreated(ApiCredentialOut):
    """Returned once: the plaintext key is never retrievable again."""

    api_key: str
