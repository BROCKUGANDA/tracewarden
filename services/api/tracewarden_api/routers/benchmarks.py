"""Benchmark datasets and versions (read + admin creation)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import BenchmarkDataset, BenchmarkVersion
from tracewarden_api.models.base import utcnow
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.common import Page
from tracewarden_api.schemas.traces import BenchmarkDatasetOut, BenchmarkVersionOut

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=80, pattern="^[a-z0-9][a-z0-9-]*$")
    description: str = ""
    source: str = "synthetic"


class VersionCreate(BaseModel):
    version: str = Field(min_length=1, max_length=32)
    case_count: int = Field(default=0, ge=0)


@router.get("/datasets", response_model=Page[BenchmarkDatasetOut])
def list_datasets(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Page[BenchmarkDatasetOut]:
    stmt = (
        select(BenchmarkDataset)
        .where(BenchmarkDataset.tenant_id == principal.tenant_id)
        .order_by(BenchmarkDataset.created_at.desc())
    )
    return paginate(session, stmt, limit=limit, offset=offset, schema=BenchmarkDatasetOut)


@router.post("/datasets", response_model=BenchmarkDatasetOut, status_code=201)
def create_dataset(
    body: DatasetCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> BenchmarkDatasetOut:
    duplicate = session.scalar(
        select(BenchmarkDataset).where(
            BenchmarkDataset.tenant_id == principal.tenant_id,
            BenchmarkDataset.slug == body.slug,
        )
    )
    if duplicate is not None:
        raise ProblemError(409, "dataset-exists", "Conflict", detail="Slug already in use.")
    dataset = BenchmarkDataset(
        tenant_id=principal.tenant_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
        source=body.source,
    )
    session.add(dataset)
    audit(
        session, request, principal, action="benchmark_dataset.create",
        resource_type="benchmark_dataset", resource_id=dataset.id, detail={"slug": body.slug},
    )
    session.commit()
    return BenchmarkDatasetOut.model_validate(dataset)


@router.get("/datasets/{dataset_id}/versions", response_model=list[BenchmarkVersionOut])
def list_versions(
    dataset_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> list[BenchmarkVersionOut]:
    dataset = session.scalar(
        select(BenchmarkDataset).where(
            BenchmarkDataset.id == dataset_id, BenchmarkDataset.tenant_id == principal.tenant_id
        )
    )
    if dataset is None:
        raise ProblemError(404, "dataset-not-found", "Not Found", detail="Unknown dataset.")
    rows = session.scalars(
        select(BenchmarkVersion)
        .where(
            BenchmarkVersion.dataset_id == dataset.id,
            BenchmarkVersion.tenant_id == principal.tenant_id,
        )
        .order_by(BenchmarkVersion.created_at.desc())
    ).all()
    return [BenchmarkVersionOut.model_validate(r) for r in rows]


@router.post("/datasets/{dataset_id}/versions", response_model=BenchmarkVersionOut, status_code=201)
def create_version(
    dataset_id: str,
    body: VersionCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> BenchmarkVersionOut:
    dataset = session.scalar(
        select(BenchmarkDataset).where(
            BenchmarkDataset.id == dataset_id, BenchmarkDataset.tenant_id == principal.tenant_id
        )
    )
    if dataset is None:
        raise ProblemError(404, "dataset-not-found", "Not Found", detail="Unknown dataset.")
    duplicate = session.scalar(
        select(BenchmarkVersion).where(
            BenchmarkVersion.dataset_id == dataset.id, BenchmarkVersion.version == body.version
        )
    )
    if duplicate is not None:
        raise ProblemError(409, "version-exists", "Conflict", detail="Version already exists.")
    version = BenchmarkVersion(
        tenant_id=principal.tenant_id,
        dataset_id=dataset.id,
        version=body.version,
        status="draft",
        case_count=body.case_count,
    )
    session.add(version)
    audit(
        session, request, principal, action="benchmark_version.create",
        resource_type="benchmark_version", resource_id=version.id,
        detail={"dataset": dataset.slug, "version": body.version},
    )
    session.commit()
    return BenchmarkVersionOut.model_validate(version)


@router.post("/versions/{version_id}/publish", response_model=BenchmarkVersionOut)
def publish_version(
    version_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> BenchmarkVersionOut:
    version = session.scalar(
        select(BenchmarkVersion).where(
            BenchmarkVersion.id == version_id, BenchmarkVersion.tenant_id == principal.tenant_id
        )
    )
    if version is None:
        raise ProblemError(404, "version-not-found", "Not Found", detail="Unknown version.")
    if version.status == "published":
        raise ProblemError(409, "already-published", "Conflict", detail="Version is published.")
    version.status = "published"
    version.published_at = utcnow()
    audit(
        session, request, principal, action="benchmark_version.publish",
        resource_type="benchmark_version", resource_id=version.id,
    )
    session.commit()
    return BenchmarkVersionOut.model_validate(version)
