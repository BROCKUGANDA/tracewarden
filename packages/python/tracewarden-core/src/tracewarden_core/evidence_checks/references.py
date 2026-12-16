"""Event-reference, existence, timestamp and causal-chain checks."""

from __future__ import annotations

from datetime import timedelta

from tracewarden_core.evidence_checks.base import CheckContext, CheckResult, IssueCode
from tracewarden_core.evidence_checks.graph import EventGraph

#: A child event timestamped before its parent by more than this is suspicious.
CLOCK_SKEW_TOLERANCE = timedelta(seconds=5)

#: Relationships whose cited event must be an ancestor of the cited sibling/child.
CAUSAL_RELATIONSHIPS = frozenset({"caused", "caused_by", "preceded", "followed", "parent", "child"})


class EventReferenceCheck:
    id = "event_reference"
    version = "1.0.0"
    description = "Every cited event exists in the trace, belongs to it, and matches the claimed relationship."
    weight = 2.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        resolved = 0
        for ref in ctx.finding.evidence:
            event = graph.get(ref.event_id)
            if event is None:
                result.add(IssueCode.EVENT_NOT_FOUND, f"event {ref.event_id!r} not found in trace", ref.event_id)
                continue
            resolved += 1
            if event.trace_id != ctx.trace.trace_id:
                result.add(
                    IssueCode.EVENT_FOREIGN_TRACE,
                    f"event {ref.event_id!r} belongs to trace {event.trace_id!r}",
                    ref.event_id,
                )
                continue
            mismatch = self._relationship_mismatch(ref.relationship, ref.event_id, event.parent_event_id, graph)
            if mismatch:
                result.add(IssueCode.RELATIONSHIP_MISMATCH, mismatch, ref.event_id)
        total = len(ctx.finding.evidence)
        result.details = {"cited": total, "resolved": resolved}
        result.score = 1.0 if total == 0 else resolved / total
        return result

    @staticmethod
    def _relationship_mismatch(relationship: str, event_id: str, parent: str | None, graph: EventGraph) -> str | None:
        rel = relationship.strip().lower()
        if rel in ("root", "origin", "first") and parent is not None:
            return f"event {event_id!r} claimed as root but has parent {parent!r}"
        if rel in ("child", "caused") and parent is None:
            return f"event {event_id!r} claimed as {rel} but has no parent"
        if rel in ("parent", "cause", "preceded") and graph.children.get(event_id):
            return None  # citing a parent: it must have children, which it does
        if rel in ("parent", "cause", "preceded") and not graph.children.get(event_id):
            return f"event {event_id!r} claimed as {rel} but has no child events"
        return None


class EvidenceExistenceCheck:
    id = "evidence_existence"
    version = "1.0.0"
    description = "A finding must cite at least one resolvable evidence reference."
    weight = 2.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        if not ctx.finding.evidence:
            result.add(IssueCode.UNSUPPORTED_CLAIM, "finding cites no evidence")
            result.score = 0.0
            result.details = {"references": 0}
            return result
        resolvable = [r.event_id for r in ctx.finding.evidence if graph.exists(r.event_id)]
        result.details = {"references": len(ctx.finding.evidence), "resolvable": len(resolvable)}
        if not resolvable:
            result.add(
                IssueCode.EVIDENCE_UNRESOLVED,
                "no cited event id resolves to a trace event",
                *(r.event_id for r in ctx.finding.evidence),
            )
        result.score = len(resolvable) / len(ctx.finding.evidence)
        return result


class TimestampConsistencyCheck:
    id = "timestamp_consistency"
    version = "1.0.0"
    description = "Cited events are ordered consistently with the evidence chain they claim."
    weight = 1.0

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        cited = [graph.get(r.event_id) for r in ctx.finding.evidence]
        events = [e for e in cited if e is not None]
        if len(events) < 2:
            result.details = {"cited_events": len(events)}
            result.score = 1.0
            return result
        events.sort(key=lambda e: e.timestamp)
        inversions = 0
        for child, parent in graph.orphan_parents():
            _ = (child, parent)  # orphan handling lives in the causal check
        for index, event in enumerate(events):
            for other in events[index + 1 :]:
                # A descendant cited earlier in time than its ancestor is inconsistent.
                if graph.is_ancestor(other.event_id, event.event_id) and other.timestamp > event.timestamp:
                    inversions += 1
                    result.add(
                        IssueCode.TIMESTAMP_INCONSISTENT,
                        f"ancestor {other.event_id!r} is timestamped after descendant {event.event_id!r}",
                        other.event_id,
                        event.event_id,
                    )
        result.details = {"cited_events": len(events), "inversions": inversions}
        result.score = 1.0 if inversions == 0 else max(0.0, 1.0 - inversions / len(events))
        return result


class CausalChainCheck:
    id = "causal_chain"
    version = "1.0.0"
    description = "The cited event graph is well-formed: no orphan parents, no cycles, causal claims respect ancestry."
    weight = 1.5

    def run(self, ctx: CheckContext) -> CheckResult:
        result = CheckResult()
        graph = EventGraph(ctx.trace)
        for child, missing in graph.orphan_parents():
            result.add(IssueCode.ORPHAN_PARENT, f"event {child!r} references missing parent {missing!r}", child, missing)
        for ref in ctx.finding.evidence:
            event = graph.get(ref.event_id)
            if event is None:
                continue
            rel = ref.relationship.strip().lower()
            if rel in ("caused_by", "after", "followed", "descendant") and not graph.ancestors(event.event_id):
                result.add(IssueCode.CAUSAL_ORDER_VIOLATION, f"event {event.event_id!r} claimed {rel} but has no ancestor chain", event.event_id)
            if rel in CAUSAL_RELATIONSHIPS and event.timestamp:
                for ancestor_id in graph.ancestors(event.event_id):
                    ancestor = graph.get(ancestor_id)
                    if ancestor is not None and ancestor.timestamp - event.timestamp > CLOCK_SKEW_TOLERANCE:
                        result.add(
                            IssueCode.CAUSAL_ORDER_VIOLATION,
                            f"event {event.event_id!r} predates its ancestor {ancestor_id!r}",
                            event.event_id,
                            ancestor_id,
                        )
        result.score = 1.0 if not result.issues else 0.0
        result.details = {"issues": len(result.issues)}
        return result
