"""Projects for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Project
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.tenancy import ProjectCreate, ProjectOut

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(
    principal: Principal = Depends(require_scope()), session: Session = Depends(get_db)
) -> list[ProjectOut]:
    rows = session.scalars(
        select(Project)
        .where(Project.tenant_id == principal.tenant_id)
        .order_by(Project.created_at.desc())
    ).all()
    return [ProjectOut.model_validate(row) for row in rows]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    body: ProjectCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> ProjectOut:
    duplicate = session.scalar(
        select(Project).where(Project.tenant_id == principal.tenant_id, Project.slug == body.slug)
    )
    if duplicate is not None:
        raise ProblemError(409, "project-exists", "Conflict", detail="Slug already in use.")
    project = Project(
        tenant_id=principal.tenant_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
    )
    session.add(project)
    audit(
        session, request, principal, action="project.create", resource_type="project",
        resource_id=project.id, detail={"slug": body.slug},
    )
    session.commit()
    return ProjectOut.model_validate(project)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> ProjectOut:
    project = session.scalar(
        select(Project).where(Project.id == project_id, Project.tenant_id == principal.tenant_id)
    )
    if project is None:
        raise ProblemError(404, "project-not-found", "Not Found", detail="Unknown project.")
    return ProjectOut.model_validate(project)


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    project = session.scalar(
        select(Project).where(Project.id == project_id, Project.tenant_id == principal.tenant_id)
    )
    if project is None:
        raise ProblemError(404, "project-not-found", "Not Found", detail="Unknown project.")
    session.delete(project)
    audit(
        session, request, principal, action="project.delete", resource_type="project",
        resource_id=project_id,
    )
    session.commit()
