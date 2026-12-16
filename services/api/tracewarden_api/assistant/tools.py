"""Read-only, tenant-scoped tools for the Warden Intelligence Assistant.

Every tool queries only the caller's tenant and returns plain JSON-able
dicts. There are deliberately no write tools: the assistant cannot mutate
state, change policies, or submit transactions by construction.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from tracewarden_core import Trace as CoreTrace

from tracewarden_api.models import (
    Agent,
    EvaluationResult,
    EvidenceReference,
    FindingRecord,
    Policy,
    PolicyVersion,
    TraceRecord,
)

RESULT_CAP = 20


def resolve_trace_record(
    session: Session, tenant_id: str, *, trace_record_id: str | None, trace_id: str | None
) -> TraceRecord | None:
    if trace_record_id:
        row = session.get(TraceRecord, trace_record_id)
        if row is not None and row.tenant_id == tenant_id:
            return row
        return None
    if trace_id:
        return session.scalar(
            select(TraceRecord).where(
                TraceRecord.tenant_id == tenant_id, TraceRecord.trace_id == trace_id
            )
        )
    return None


def get_trace(session: Session, tenant_id: str, record: TraceRecord) -> dict[str, Any]:
    payload = record.payload if isinstance(record.payload, dict) else {}
    events = payload.get("events") or []
    return {
        "id": record.id,
        "trace_id": record.trace_id,
        "source_system": record.source_system,
        "event_count": record.event_count,
        "events": [
            {
                "event_id": e.get("event_id"),
                "action": e.get("action"),
                "actor": e.get("actor"),
                "tool": e.get("tool"),
                "resource": e.get("resource"),
                "execution_result": (e.get("execution_result") or {}).get("value")
                if isinstance(e.get("execution_result"), dict)
                else e.get("execution_result"),
            }
            for e in events[:RESULT_CAP]
            if isinstance(e, dict)
        ],
    }


def list_findings(
    session: Session,
    tenant_id: str,
    *,
    trace_record_id: str | None = None,
    severity: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(FindingRecord).where(FindingRecord.tenant_id == tenant_id)
    if trace_record_id:
        stmt = stmt.where(FindingRecord.trace_record_id == trace_record_id)
    if severity:
        stmt = stmt.where(FindingRecord.severity == severity)
    rows = session.scalars(stmt.order_by(FindingRecord.created_at.desc()).limit(RESULT_CAP)).all()
    return [
        {
            "id": r.id,
            "finding_ref": r.finding_ref,
            "category": r.category,
            "severity": r.severity,
            "confidence": r.confidence,
            "verification_status": r.verification_status,
            "summary": r.summary,
            "trace_record_id": r.trace_record_id,
        }
        for r in rows
    ]


def _finding_row(session: Session, tenant_id: str, finding_id: str) -> FindingRecord | None:
    row = session.get(FindingRecord, finding_id)
    if row is None or row.tenant_id != tenant_id:
        return None
    return row


def get_evidence(session: Session, tenant_id: str, finding_id: str) -> dict[str, Any] | None:
    finding = _finding_row(session, tenant_id, finding_id)
    if finding is None:
        return None
    refs = session.scalars(
        select(EvidenceReference).where(
            EvidenceReference.finding_id == finding.id,
            EvidenceReference.tenant_id == tenant_id,
        )
    ).all()
    return {
        "finding": {
            "id": finding.id,
            "finding_ref": finding.finding_ref,
            "category": finding.category,
            "severity": finding.severity,
            "confidence": finding.confidence,
            "verification_status": finding.verification_status,
            "summary": finding.summary,
        },
        "evidence": [
            {
                "id": r.id,
                "event_id": r.event_id,
                "relationship": r.relationship,
                "supporting": r.supporting,
                "resolved": r.resolved,
            }
            for r in refs
        ],
    }


def compare_evaluations(
    session: Session, tenant_id: str, *, trace_record_id: str | None
) -> list[dict[str, Any]]:
    from tracewarden_api.models import AnalysisTask

    stmt = (
        select(EvaluationResult)
        .where(EvaluationResult.tenant_id == tenant_id)
        .order_by(EvaluationResult.created_at.desc())
        .limit(RESULT_CAP)
    )
    if trace_record_id:
        stmt = (
            stmt.join(AnalysisTask, AnalysisTask.id == EvaluationResult.analysis_task_id)
            .where(
                AnalysisTask.tenant_id == tenant_id,
                AnalysisTask.trace_record_id == trace_record_id,
            )
        )
    rows = session.scalars(stmt).all()
    return [
        {
            "id": r.id,
            "miner_id": r.miner_id,
            "evidence_score": r.evidence_score,
            "composite": r.composite,
            "scoring_mode": (r.details or {}).get("scoring_mode", "evidence_only")
            if isinstance(r.details, dict)
            else "evidence_only",
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def list_agents(session: Session, tenant_id: str) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(Agent).where(Agent.tenant_id == tenant_id).limit(RESULT_CAP)
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "slug": r.slug,
            "declared_tools": r.declared_tools,
            "status": r.status,
        }
        for r in rows
    ]


def _actions_from_policy_body(body: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    raw = body.get("actions")
    if isinstance(raw, list):
        actions.extend(a for a in raw if isinstance(a, dict) and "kind" in a)
    deny_tools = body.get("deny_tools")
    if isinstance(deny_tools, list) and deny_tools:
        actions.append({"kind": "tool_isolation", "tools": [str(t) for t in deny_tools]})
    deny_resources = body.get("deny_resources")
    if isinstance(deny_resources, list) and deny_resources:
        actions.append(
            {"kind": "resource_restriction", "resources": [str(r) for r in deny_resources]}
        )
    return actions


def get_policy_impact(
    session: Session, tenant_id: str, *, policy_id: str, record: TraceRecord
) -> dict[str, Any]:
    """Simulate a published policy body against a trace (in-process sandbox).

    Simulation only: this runs the pure ``ReplayEngine`` interpreter and
    never executes tools or touches production systems.
    """
    policy = session.get(Policy, policy_id)
    if policy is None or policy.tenant_id != tenant_id:
        return {"available": False, "reason": "policy-not-found"}
    version = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy.id,
            PolicyVersion.tenant_id == tenant_id,
            PolicyVersion.status == "published",
        )
    )
    if version is None:
        return {"available": False, "reason": "no-published-version"}
    actions = _actions_from_policy_body(version.body or {})
    if not actions:
        return {"available": False, "reason": "policy-body-has-no-simulatables"}
    try:
        from tracewarden_sandbox.actions.library import RemediationAction
        from tracewarden_sandbox.policies import PolicyLibrary
        from tracewarden_sandbox.replay.engine import RemediationPlan as SandboxPlan
        from tracewarden_sandbox.replay.engine import ReplayEngine
    except ImportError:
        return {"available": False, "reason": "sandbox-unavailable"}
    try:
        sandbox_actions = [RemediationAction.model_validate(a) for a in actions]
        trace = CoreTrace.model_validate(record.payload)
        result = ReplayEngine(PolicyLibrary.load()).replay(
            trace,
            SandboxPlan(
                plan_id=f"assistant-{policy.id}",
                trace_id=record.trace_id,
                actions=sandbox_actions,
            ),
        )
    except Exception as exc:  # noqa: BLE001 — simulation errors are reported, not hidden
        return {"available": False, "reason": f"simulation-error: {str(exc)[:300]}"}
    return {
        "available": True,
        "policy_id": policy.id,
        "policy_version": version.version,
        "passed": result.passed,
        "metrics": result.metrics.model_dump(),
        "unsafe_blocked_event_ids": result.unsafe_blocked_event_ids,
        "legitimate_blocked_event_ids": result.legitimate_blocked_event_ids,
        "notes": result.notes,
    }
