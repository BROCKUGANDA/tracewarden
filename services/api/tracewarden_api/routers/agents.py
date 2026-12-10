"""Agent registry: declared identity vs observed behaviour from linked traces."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_api.models import Agent, Project, TraceEventRecord, TraceRecord
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit, paginate
from tracewarden_api.schemas.agents import AgentCreate, AgentOut, AgentUpdate
from tracewarden_api.schemas.common import Page

router = APIRouter(prefix="/agents", tags=["agents"])


def _observed(session: Session, agent: Agent) -> tuple[int, list[str]]:
    """Trace count and distinct tools observed on traces linked to the agent."""
    trace_count = (
        session.scalar(
            select(func.count())
            .select_from(TraceRecord)
            .where(
                TraceRecord.tenant_id == agent.tenant_id,
                TraceRecord.agent_id == agent.id,
            )
        )
        or 0
    )
    tools = session.scalars(
        select(TraceEventRecord.tool)
        .join(TraceRecord, TraceRecord.id == TraceEventRecord.trace_record_id)
        .where(
            TraceRecord.tenant_id == agent.tenant_id,
            TraceRecord.agent_id == agent.id,
            TraceEventRecord.tool.is_not(None),
        )
        .distinct()
    ).all()
    return int(trace_count), sorted({t for t in tools if t})


def _agent_out(session: Session, agent: Agent) -> AgentOut:
    trace_count, observed = _observed(session, agent)
    declared = set(agent.declared_tools or [])
    out = AgentOut.model_validate(agent)
    out.trace_count = trace_count
    out.observed_tools = observed
    out.undeclared_tools = sorted(set(observed) - declared)
    out.registered_at = agent.created_at
    return out


def _get_agent(session: Session, tenant_id: str, agent_id: str) -> Agent:
    agent = session.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == tenant_id)
    )
    if agent is None:
        raise ProblemError(404, "agent-not-found", "Not Found", detail="Unknown agent.")
    return agent


def _check_project(session: Session, tenant_id: str, project_id: str | None) -> None:
    if project_id is None:
        return
    project = session.scalar(
        select(Project).where(Project.id == project_id, Project.tenant_id == tenant_id)
    )
    if project is None:
        raise ProblemError(404, "project-not-found", "Not Found", detail="Unknown project.")


@router.get("", response_model=Page[AgentOut])
def list_agents(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Page[AgentOut]:
    stmt = (
        select(Agent)
        .where(Agent.tenant_id == principal.tenant_id)
        .order_by(Agent.created_at.desc())
    )
    return paginate(
        session, stmt, limit=limit, offset=offset, schema=AgentOut,
        mapper=lambda a: _agent_out(session, a),
    )


@router.post("", response_model=AgentOut, status_code=201)
def create_agent(
    body: AgentCreate,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
) -> AgentOut:
    _check_project(session, principal.tenant_id, body.project_id)
    existing = session.scalar(
        select(Agent).where(
            Agent.tenant_id == principal.tenant_id, Agent.slug == body.slug
        )
    )
    if existing is not None:
        raise ProblemError(409, "agent-slug-exists", "Conflict", detail="Agent slug already registered.")
    agent = Agent(
        tenant_id=principal.tenant_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
        framework=body.framework,
        model_provider=body.model_provider,
        model_version=body.model_version,
        environment_kind=body.environment_kind,
        project_id=body.project_id,
        declared_tools=sorted(set(body.declared_tools)),
        declared_permissions=body.declared_permissions,
    )
    session.add(agent)
    session.flush()
    audit(
        session, request, principal, action="agent.register", resource_type="agent",
        resource_id=agent.id, detail={"slug": agent.slug},
    )
    session.commit()
    session.refresh(agent)
    return _agent_out(session, agent)


@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(
    agent_id: str,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> AgentOut:
    return _agent_out(session, _get_agent(session, principal.tenant_id, agent_id))


@router.patch("/{agent_id}", response_model=AgentOut)
def update_agent(
    agent_id: str,
    body: AgentUpdate,
    request: Request,
    principal: Principal = Depends(require_role("analyst")),
    session: Session = Depends(get_db),
) -> AgentOut:
    agent = _get_agent(session, principal.tenant_id, agent_id)
    if body.project_id is not None:
        _check_project(session, principal.tenant_id, body.project_id)
    for field in (
        "name", "description", "framework", "model_provider", "model_version",
        "environment_kind", "status", "project_id", "declared_permissions",
    ):
        value = getattr(body, field)
        if value is not None:
            setattr(agent, field, value)
    if body.declared_tools is not None:
        agent.declared_tools = sorted(set(body.declared_tools))
    session.flush()
    audit(
        session, request, principal, action="agent.update", resource_type="agent",
        resource_id=agent.id,
    )
    session.commit()
    session.refresh(agent)
    return _agent_out(session, agent)


@router.delete("/{agent_id}", status_code=204)
def delete_agent(
    agent_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> None:
    agent = _get_agent(session, principal.tenant_id, agent_id)
    session.delete(agent)
    audit(
        session, request, principal, action="agent.delete", resource_type="agent",
        resource_id=agent_id,
    )
    session.commit()
