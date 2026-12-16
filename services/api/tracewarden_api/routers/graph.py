"""Cross-investigation intelligence graph over recorded relationships.

Every edge comes from a recorded row (foreign key or stored reference);
nothing is inferred. Nodes are tenant-scoped and window-bounded, expanded
breadth-first from the requested focal kind.
"""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.models import (
    Agent,
    AnalysisTask,
    EvaluationResult,
    EvidenceReference,
    FindingRecord,
    Incident,
    MinerIdentity,
    Policy,
    TraceRecord,
)

router = APIRouter(prefix="/graph", tags=["graph"])

GraphKind = Literal["agent", "finding", "miner"]


class GraphNode(BaseModel):
    id: str
    kind: str
    label: str


class GraphEdge(BaseModel):
    source: str
    target: str
    kind: str
    source_kind: Literal["recorded"] = "recorded"
    observed_at: str | None = None


class GraphOut(BaseModel):
    kind: str
    depth: int
    window_days: int
    truncated: bool
    nodes: list[GraphNode]
    edges: list[GraphEdge]


def _iso(value: Any) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


@router.get("", response_model=GraphOut)
def get_graph(
    kind: GraphKind = Query(default="agent"),
    depth: int = Query(default=2, ge=1, le=3),
    window_days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=200, ge=1, le=1000),
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> GraphOut:
    tenant = principal.tenant_id
    cutoff = datetime.now(UTC) - timedelta(days=window_days)

    agents = session.scalars(
        select(Agent).where(Agent.tenant_id == tenant).limit(500)
    ).all()
    traces = session.scalars(
        select(TraceRecord)
        .where(TraceRecord.tenant_id == tenant, TraceRecord.created_at >= cutoff)
        .order_by(TraceRecord.created_at.desc())
        .limit(500)
    ).all()
    findings = session.scalars(
        select(FindingRecord)
        .where(FindingRecord.tenant_id == tenant, FindingRecord.created_at >= cutoff)
        .order_by(FindingRecord.created_at.desc())
        .limit(500)
    ).all()
    finding_ids = {f.id for f in findings}
    incidents = session.scalars(
        select(Incident)
        .where(Incident.tenant_id == tenant, Incident.finding_id.in_(finding_ids or [""]))
        .limit(200)
    ).all() if finding_ids else []
    evidence_refs = session.scalars(
        select(EvidenceReference)
        .where(
            EvidenceReference.tenant_id == tenant,
            EvidenceReference.finding_id.in_(finding_ids or [""]),
        )
        .limit(1000)
    ).all() if finding_ids else []
    policies = session.scalars(
        select(Policy).where(Policy.tenant_id == tenant).limit(200)
    ).all()
    trace_ids = {t.id for t in traces}
    tasks = session.scalars(
        select(AnalysisTask)
        .where(
            AnalysisTask.tenant_id == tenant,
            AnalysisTask.trace_record_id.in_(trace_ids or [""]),
        )
        .limit(500)
    ).all() if trace_ids else []
    task_by_id = {t.id: t for t in tasks}
    evaluations = session.scalars(
        select(EvaluationResult)
        .where(
            EvaluationResult.tenant_id == tenant,
            EvaluationResult.created_at >= cutoff,
        )
        .order_by(EvaluationResult.created_at.desc())
        .limit(500)
    ).all()
    evaluations = [e for e in evaluations if e.analysis_task_id in task_by_id]
    miner_ids = {e.miner_id for e in evaluations if e.miner_id}
    miners = session.scalars(
        select(MinerIdentity)
        .where(MinerIdentity.tenant_id == tenant, MinerIdentity.id.in_(miner_ids or [""]))
    ).all() if miner_ids else []
    miner_by_id = {m.id: m for m in miners}

    nodes: dict[str, GraphNode] = {}
    adjacency: dict[str, list[tuple[str, GraphEdge]]] = {}

    def _node(node_id: str, node_kind: str, label: str) -> str:
        key = f"{node_kind}:{node_id}"
        nodes.setdefault(key, GraphNode(id=key, kind=node_kind, label=label))
        return key

    def _edge(source_key: str, target_key: str, edge_kind: str, observed_at: Any) -> None:
        edge = GraphEdge(
            source=source_key,
            target=target_key,
            kind=edge_kind,
            observed_at=_iso(observed_at),
        )
        adjacency.setdefault(source_key, []).append((target_key, edge))
        reverse = GraphEdge(
            source=target_key,
            target=source_key,
            kind=edge_kind,
            observed_at=_iso(observed_at),
        )
        adjacency.setdefault(target_key, []).append((source_key, reverse))

    agent_keys: dict[str, str] = {}
    for a in agents:
        agent_keys[a.id] = _node(a.id, "agent", a.name or a.slug)
    trace_keys: dict[str, str] = {}
    for t in traces:
        trace_keys[t.id] = _node(t.id, "trace", t.trace_id)
        if t.agent_id and t.agent_id in agent_keys:
            _edge(agent_keys[t.agent_id], trace_keys[t.id], "executed", t.created_at)
    finding_keys: dict[str, str] = {}
    for f in findings:
        finding_keys[f.id] = _node(f.id, "finding", f.finding_ref or f.category)
        if f.trace_record_id in trace_keys:
            _edge(trace_keys[f.trace_record_id], finding_keys[f.id], "produced", f.created_at)
    for ref in evidence_refs:
        if ref.finding_id in finding_keys:
            ev_key = _node(ref.id, "evidence", ref.event_id)
            _edge(finding_keys[ref.finding_id], ev_key, "cites", None)
    for inc in incidents:
        if inc.finding_id in finding_keys:
            inc_key = _node(inc.id, "incident", inc.title or inc.incident_ref)
            _edge(finding_keys[inc.finding_id], inc_key, "opened", inc.created_at)
    policy_by_slug = {p.slug: p for p in policies}
    for f in findings:
        policy = policy_by_slug.get(f.policy_reference or "")
        if policy is not None and f.id in finding_keys:
            pol_key = _node(policy.id, "policy", policy.name or policy.slug)
            _edge(pol_key, finding_keys[f.id], "referenced_by", f.created_at)
    miner_keys: dict[str, str] = {}
    for m in miners:
        miner_keys[m.id] = _node(m.id, "miner", m.hotkey or m.id)
    for e in evaluations:
        task = task_by_id.get(e.analysis_task_id or "")
        if task is None or task.trace_record_id not in trace_keys:
            continue
        eval_key = _node(e.id, "evaluation", f"evaluation {(e.composite or 0):.2f}")
        _edge(trace_keys[task.trace_record_id], eval_key, "evaluated", e.created_at)
        miner = miner_by_id.get(e.miner_id or "")
        if miner is not None:
            _edge(eval_key, miner_keys[miner.id], "by_miner", e.created_at)

    seed_keys = {
        "agent": list(agent_keys.values()),
        "finding": list(finding_keys.values()),
        "miner": list(miner_keys.values()),
    }[kind]

    visited: dict[str, int] = {}
    queue: deque[str] = deque()
    for key in seed_keys:
        if key not in visited:
            visited[key] = 0
            queue.append(key)
    truncated = False
    while queue:
        key = queue.popleft()
        level = visited[key]
        if level >= depth:
            continue
        for neighbour, _edge_obj in adjacency.get(key, []):
            if neighbour in visited:
                continue
            if len(visited) >= limit:
                truncated = True
                queue.clear()
                break
            visited[neighbour] = level + 1
            queue.append(neighbour)

    visited_keys = set(visited)
    out_nodes = [nodes[k] for k in sorted(visited_keys)]
    seen_edges: dict[tuple[str, str, str], GraphEdge] = {}
    for key in visited_keys:
        for _neighbour, edge in adjacency.get(key, []):
            if edge.target in visited_keys:
                seen_edges[(edge.source, edge.target, edge.kind)] = edge
    if len(visited_keys) >= limit and adjacency:
        # More neighbours existed than fit: surface truncation honestly.
        if any(len(adjacency.get(k, [])) > 0 for k in visited_keys):
            truncated = truncated or len(visited_keys) >= limit

    return GraphOut(
        kind=kind,
        depth=depth,
        window_days=window_days,
        truncated=truncated,
        nodes=out_nodes,
        edges=sorted(seen_edges.values(), key=lambda e: (e.source, e.target, e.kind)),
    )
