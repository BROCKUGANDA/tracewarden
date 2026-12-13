"""Environments for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Environment, Project
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.tenancy import EnvironmentCreate, EnvironmentOut

router = APIRouter(prefix="/environments", tags=["environments"])


@router.get("", response_model=list[EnvironmentOut])
def list_environments(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    project_id: str | None = Query(default=None),
) -> list[EnvironmentOut]:
    stmt = select(Environment).where(Environment.tenant_id == principal.tenant_id)
    if project_id is not None:
        stmt = stmt.where(Environment.project_id == project_id)
    rows = session.scalars(stmt.order_by(Environment.created_at.desc())).all()
    return [EnvironmentOut.model_validate(row) for row in rows]


@router.post("", response_model=EnvironmentOut, status_code=201)
def create_environment(
    body: EnvironmentCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> EnvironmentOut:
    if body.project_id is not None:
        project = session.scalar(
            select(Project).where(
                Project.id == body.project_id, Project.tenant_id == principal.tenant_id
            )
        )
        if project is None:
            raise ProblemError(404, "project-not-found", "Not Found", detail="Unknown project.")
    duplicate = session.scalar(
        select(Environment).where(
            Environment.tenant_id == principal.tenant_id,
            Environment.project_id == body.project_id,
            Environment.slug == body.slug,
        )
    )
    if duplicate is not None:
        raise ProblemError(409, "environment-exists", "Conflict", detail="Slug already in use.")
    environment = Environment(
        tenant_id=principal.tenant_id,
        project_id=body.project_id,
        name=body.name,
        slug=body.slug,
        kind=body.kind,
    )
    session.add(environment)
    audit(
        session, request, principal, action="environment.create", resource_type="environment",
        resource_id=environment.id, detail={"slug": body.slug, "project_id": body.project_id},
    )
    session.commit()
    return EnvironmentOut.model_validate(environment)


@router.delete("/{environment_id}", status_code=204)
def delete_environment(
    environment_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    environment = session.scalar(
        select(Environment).where(
            Environment.id == environment_id, Environment.tenant_id == principal.tenant_id
        )
    )
    if environment is None:
        raise ProblemError(
            404, "environment-not-found", "Not Found", detail="Unknown environment."
        )
    session.delete(environment)
    audit(
        session, request, principal, action="environment.delete", resource_type="environment",
        resource_id=environment_id,
    )
    session.commit()
