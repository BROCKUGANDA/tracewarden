"""Integrity checks over canonical events.

Mirrors the semantics of ``validateTrace`` in @tracewarden/shared-types and
``Trace`` in tracewarden-core: unique event ids, resolvable parents, no parent
cycles, a supported schema major and a bounded parent depth. Every problem is
reported with the stable code from the ingestion failure catalog.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .canonical import CanonicalEvent
from .codes import IngestionErrorCode, IngestionIssue, issue


@dataclass
class IntegrityReport:
    issues: list[IngestionIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


def check_schema_version(
    schema_version: str | None, supported_majors: frozenset[str]
) -> list[IngestionIssue]:
    if schema_version is None:
        return []
    major = schema_version.split(".")[0]
    if major not in supported_majors:
        return [
            issue(
                IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION,
                f"schema_version {schema_version!r} is not supported; this service accepts "
                f"major version(s) {', '.join(sorted(supported_majors))}. "
                "Re-emit the trace with a supported schema version.",
                pointer="/schema_version",
            )
        ]
    return []


def check_integrity(
    events: list[CanonicalEvent],
    *,
    trace_id: str | None = None,
    max_events: int | None = None,
    max_parent_depth: int | None = None,
) -> IntegrityReport:
    report = IntegrityReport()

    if not events:
        report.issues.append(issue(IngestionErrorCode.EMPTY_TRACE, "trace contains no events"))
        return report

    if max_events is not None and len(events) > max_events:
        report.issues.append(issue(
            IngestionErrorCode.TOO_MANY_EVENTS,
            f"{len(events)} events exceeds the limit of {max_events}",
            pointer="/events",
        ))

    seen: set[str] = set()
    for event in events:
        if event.event_id in seen:
            report.issues.append(issue(
                IngestionErrorCode.DUPLICATE_EVENT_ID,
                f"duplicate event_id {event.event_id!r}",
                event_id=event.event_id,
            ))
        seen.add(event.event_id)

    by_id = {e.event_id: e for e in events}
    for event in events:
        parent = event.parent_event_id
        if parent is not None and parent not in by_id:
            report.issues.append(issue(
                IngestionErrorCode.INVALID_PARENT,
                f"event {event.event_id!r} references missing parent {parent!r}",
                event_id=event.event_id,
                field="parent_event_id",
            ))

    # Cycle detection with iterative coloring: 0 unvisited, 1 on path, 2 done.
    state: dict[str, int] = {}
    reported_cycles: set[str] = set()
    for start in by_id:
        if state.get(start) == 2:
            continue
        path: list[str] = []
        cursor: str | None = start
        while cursor is not None and cursor in by_id:
            s = state.get(cursor, 0)
            if s == 1:
                cycle_member = cursor
                if cycle_member not in reported_cycles:
                    reported_cycles.add(cycle_member)
                    report.issues.append(issue(
                        IngestionErrorCode.CYCLE,
                        f"parent cycle involving {cycle_member!r}",
                        event_id=cycle_member,
                    ))
                break
            if s == 2:
                break
            state[cursor] = 1
            path.append(cursor)
            cursor = by_id[cursor].parent_event_id
        for node in path:
            state[node] = 2

    if max_parent_depth is not None:
        for event in events:
            depth = 0
            depth_cursor: str | None = event.event_id
            visited: set[str] = set()
            while depth_cursor is not None and depth_cursor in by_id and depth_cursor not in visited:
                visited.add(depth_cursor)
                depth += 1
                depth_cursor = by_id[depth_cursor].parent_event_id
            if depth > max_parent_depth:
                report.issues.append(issue(
                    IngestionErrorCode.NESTING_TOO_DEEP,
                    f"parent chain of {event.event_id!r} is {depth} deep, "
                    f"limit {max_parent_depth}",
                    event_id=event.event_id,
                ))
                break

    if trace_id is not None:
        # Events whose source declared a different enclosing trace id mean an
        # adapter mis-mapped ids or a multi-trace payload was submitted as one.
        mismatched = [
            e for e in events
            if e.attributes.get("source_trace_id") not in (None, trace_id)
        ]
        if mismatched:
            report.issues.append(issue(
                IngestionErrorCode.TRACE_ID_MISMATCH,
                f"{len(mismatched)} event(s) belong to another trace id "
                f"(e.g. {mismatched[0].attributes.get('source_trace_id')!r})",
                pointer="/events",
                event_id=mismatched[0].event_id,
            ))

    return report


def primary_code(issues: list[IngestionIssue]) -> IngestionErrorCode | None:
    """Pick the most specific code to headline a multi-issue rejection."""
    if not issues:
        return None
    priority = [
        IngestionErrorCode.TOO_MANY_EVENTS,
        IngestionErrorCode.UNSUPPORTED_SCHEMA_VERSION,
        IngestionErrorCode.CYCLE,
        IngestionErrorCode.DUPLICATE_EVENT_ID,
        IngestionErrorCode.INVALID_PARENT,
        IngestionErrorCode.NESTING_TOO_DEEP,
        IngestionErrorCode.TRACE_ID_MISMATCH,
        IngestionErrorCode.EMPTY_TRACE,
        IngestionErrorCode.MISSING_TIMESTAMP,
        IngestionErrorCode.INVALID_TIMESTAMP,
        IngestionErrorCode.MALFORMED_EVENT,
    ]
    counts: dict[IngestionErrorCode, int] = {}
    for it in issues:
        counts[it.code] = counts.get(it.code, 0) + 1
    for code in priority:
        if code in counts:
            return code
    return issues[0].code
