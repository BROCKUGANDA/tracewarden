"""Tenant settings, including data privacy and retention."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import PrivacySettings
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.tenancy import PrivacySettingsOut, PrivacySettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])

_DEFAULT_RETENTION_DAYS = 30
_DEFAULT_REGION = "us-east-1"


def _get_or_create_privacy(session: Session, tenant_id: str) -> PrivacySettings:
    row = session.scalar(
        select(PrivacySettings).where(PrivacySettings.tenant_id == tenant_id)
    )
    if row is None:
        row = PrivacySettings(
            tenant_id=tenant_id,
            data_retention_days=_DEFAULT_RETENTION_DAYS,
            training_opt_out=False,
            region=_DEFAULT_REGION,
        )
        session.add(row)
        session.flush()
    return row


@router.get("/privacy", response_model=PrivacySettingsOut)
def get_privacy_settings(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> PrivacySettingsOut:
    row = _get_or_create_privacy(session, principal.tenant_id)
    session.commit()
    return PrivacySettingsOut.model_validate(row)


@router.put("/privacy", response_model=PrivacySettingsOut)
def update_privacy_settings(
    body: PrivacySettingsUpdate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> PrivacySettingsOut:
    row = _get_or_create_privacy(session, principal.tenant_id)
    if body.data_retention_days is not None:
        row.data_retention_days = body.data_retention_days
    if body.training_opt_out is not None:
        row.training_opt_out = body.training_opt_out
    if body.region is not None:
        row.region = body.region
    audit(
        session, request, principal, action="privacy_settings.update",
        resource_type="privacy_settings", resource_id=row.id,
        detail={
            "data_retention_days": row.data_retention_days,
            "training_opt_out": row.training_opt_out,
            "region": row.region,
        },
    )
    session.commit()
    return PrivacySettingsOut.model_validate(row)
