"""Remediation plans, replays and verification history for the current tenant."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_role, require_scope
from tracewarden_core import Trace as CoreTrace

from tracewarden_api.models import (
    FindingRecord,
    Incident,
    RemediationPlan,
    ReplayRecord,
    TraceRecord,
    VerificationRecord,
)
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.remediation import (
    PlanStatus,
    RemediationPlanCreate,
    RemediationPlanOut,
    ReplayRecordCreate,
    ReplayRecordOut,
    ReplayStatus,
    VerificationRecordCreate,
    VerificationRecordOut,
    VerificationStatus,
)

router = APIRouter(prefix="/remediation", tags=["remediation"])


def _check_references(
    session: Session,
    tenant_id: str,
    *,
    finding_id: str | None,
    incident_id: str | None,
) -> None:
    """Every referenced row must belong to the caller's tenant."""
    if finding_id is not None:
        finding = session.scalar(
            select(FindingRecord).where(
                FindingRecord.id == finding_id, FindingRecord.tenant_id == tenant_id
            )
        )
        if finding is None:
            raise ProblemError(404, "finding-not-found", "Not Found", detail="Unknown finding.")
    if incident_id is not None:
        incident = session.scalar(
            select(Incident).where(
                Incident.id == incident_id, Incident.tenant_id == tenant_id
            )
        )
        if incident is None:
            raise ProblemError(404, "incident-not-found", "Not Found", detail="Unknown incident.")


@router.get("/plans", response_model=list[RemediationPlanOut])
def list_plans(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: PlanStatus | None = Query(default=None),
) -> list[RemediationPlanOut]:
    stmt = select(RemediationPlan).where(RemediationPlan.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(RemediationPlan.status == status)
    rows = session.scalars(stmt.order_by(RemediationPlan.created_at.desc())).all()
    return [RemediationPlanOut.model_validate(row) for row in rows]


@router.post("/plans", response_model=RemediationPlanOut, status_code=201)
def create_plan(
    body: RemediationPlanCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> RemediationPlanOut:
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    plan = RemediationPlan(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        title=body.title,
        status=body.status,
        priority=body.priority,
        steps=body.steps,
        detail=body.detail,
        due_at=body.due_at,
    )
    session.add(plan)
    audit(
        session, request, principal, action="remediation_plan.create",
        resource_type="remediation_plan", resource_id=plan.id,
        detail={"status": body.status},
    )
    session.commit()
    return RemediationPlanOut.model_validate(plan)


@router.get("/replays", response_model=list[ReplayRecordOut])
def list_replays(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: ReplayStatus | None = Query(default=None),
) -> list[ReplayRecordOut]:
    stmt = select(ReplayRecord).where(ReplayRecord.tenant_id == principal.tenant_id)
    if status is not None:
        stmt = stmt.where(ReplayRecord.status == status)
    rows = session.scalars(stmt.order_by(ReplayRecord.created_at.desc())).all()
    return [ReplayRecordOut.model_validate(row) for row in rows]


def _resolve_plan_actions(
    session: Session, tenant_id: str, body: ReplayRecordCreate
) -> list[dict]:
    if body.actions:
        return list(body.actions)
    if body.plan_id is not None:
        plan = session.scalar(
            select(RemediationPlan).where(
                RemediationPlan.id == body.plan_id,
                RemediationPlan.tenant_id == tenant_id,
            )
        )
        if plan is None:
            raise ProblemError(
                404, "remediation-plan-not-found", "Not Found", detail="Unknown remediation plan."
            )
        candidates: list = []
        detail_actions = plan.detail.get("actions") if isinstance(plan.detail, dict) else None
        if isinstance(detail_actions, list):
            candidates.extend(a for a in detail_actions if isinstance(a, dict) and "kind" in a)
        candidates.extend(
            s for s in plan.steps if isinstance(s, dict) and "kind" in s
        )
        return candidates
    return []


@router.post("/replays", response_model=ReplayRecordOut, status_code=201)
def create_replay(
    body: ReplayRecordCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> ReplayRecordOut:
    """Run a real sandbox replay and persist the engine-computed outcome.

    The caller supplies references and proposed actions; the status is
    computed by ``ReplayEngine`` (``passed`` iff ``unsafe_after == 0`` and
    legitimate functionality is preserved), never taken from the request.
    """
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    finding: FindingRecord | None = None
    if body.finding_id is not None:
        finding = session.scalar(
            select(FindingRecord).where(
                FindingRecord.id == body.finding_id,
                FindingRecord.tenant_id == principal.tenant_id,
            )
        )
    if finding is None:
        raise ProblemError(
            422, "replay-needs-finding", "Invalid replay",
            detail="A replay requires a finding_id so the source trace can be loaded.",
        )
    trace_record = session.get(TraceRecord, finding.trace_record_id)
    if trace_record is None or trace_record.tenant_id != principal.tenant_id:
        raise ProblemError(404, "trace-not-found", "Not Found", detail="Unknown trace.")
    action_dicts = _resolve_plan_actions(session, principal.tenant_id, body)
    if not action_dicts:
        raise ProblemError(
            422, "replay-needs-actions", "Invalid replay",
            detail="Supply actions, or reference a remediation plan carrying actions.",
        )
    try:
        from tracewarden_sandbox.actions.library import RemediationAction
        from tracewarden_sandbox.policies import PolicyLibrary
        from tracewarden_sandbox.replay.engine import RemediationPlan as SandboxPlan
        from tracewarden_sandbox.replay.engine import ReplayEngine
    except ImportError:
        raise ProblemError(
            503, "remediation-sandbox-unavailable", "Service Unavailable",
            detail="Remediation sandbox is not installed in this deployment.",
        ) from None
    try:
        actions = [RemediationAction.model_validate(a) for a in action_dicts]
    except Exception as exc:
        raise ProblemError(
            422, "invalid-action", "Invalid action", detail=str(exc)[:500]
        ) from None
    baseline_policy = (
        body.policy_version or finding.policy_reference or "baseline@1.0.0"
    )
    sandbox_plan = SandboxPlan(
        plan_id=body.plan_id or f"api-{finding.id}",
        trace_id=trace_record.trace_id,
        baseline_policy=baseline_policy,
        actions=actions,
        finding_id=getattr(finding, "finding_ref", finding.id),
    )
    try:
        result = ReplayEngine(PolicyLibrary.load()).replay(
            CoreTrace.model_validate(trace_record.payload), sandbox_plan
        )
    except KeyError as exc:
        raise ProblemError(
            422, "unknown-policy-version", "Invalid policy version", detail=str(exc)[:500]
        ) from None
    status = "passed" if result.passed else "failed"
    detail: dict = dict(body.detail)
    detail.update(
        {
            "metrics": result.metrics.model_dump(),
            "policy_version": result.policy_version,
            "baseline_policy": baseline_policy,
            "unsafe_blocked_event_ids": result.unsafe_blocked_event_ids,
            "legitimate_blocked_event_ids": result.legitimate_blocked_event_ids,
            "notes": result.notes,
            "replay_id": result.replay_id,
            "actions": [a.model_dump(mode="json") for a in actions],
        }
    )
    replay = ReplayRecord(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        status=status,
        detail=detail,
    )
    session.add(replay)
    from tracewarden_api.services.notifications import notify

    notify(
        session,
        principal.tenant_id,
        kind="replay.completed",
        title=f"Replay {status} for finding {finding.finding_ref}",
        body=f"Replay {result.replay_id} finished with status {status}.",
        user_id=principal.user.id,
        dedupe_key=f"replay:{result.replay_id}",
    )
    audit(
        session, request, principal, action="replay_record.create",
        resource_type="replay_record", resource_id=replay.id,
        detail={"status": status, "replay_id": result.replay_id},
    )
    session.commit()
    return ReplayRecordOut.model_validate(replay)


@router.get("/verifications", response_model=list[VerificationRecordOut])
def list_verifications(
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    status: VerificationStatus | None = Query(default=None),
) -> list[VerificationRecordOut]:
    stmt = select(VerificationRecord).where(
        VerificationRecord.tenant_id == principal.tenant_id
    )
    if status is not None:
        stmt = stmt.where(VerificationRecord.status == status)
    rows = session.scalars(stmt.order_by(VerificationRecord.created_at.desc())).all()
    return [VerificationRecordOut.model_validate(row) for row in rows]


@router.post("/verifications", response_model=VerificationRecordOut, status_code=201)
def create_verification(
    body: VerificationRecordCreate,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> VerificationRecordOut:
    _check_references(
        session, principal.tenant_id, finding_id=body.finding_id, incident_id=body.incident_id
    )
    verification = VerificationRecord(
        tenant_id=principal.tenant_id,
        finding_id=body.finding_id,
        incident_id=body.incident_id,
        status=body.status,
        detail=body.detail,
    )
    session.add(verification)
    audit(
        session, request, principal, action="verification_record.create",
        resource_type="verification_record", resource_id=verification.id,
        detail={"status": body.status},
    )
    session.commit()
    return VerificationRecordOut.model_validate(verification)
