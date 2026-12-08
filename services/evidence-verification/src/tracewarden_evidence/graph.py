"""Event-graph helpers over a Trace: parent links, ancestry and ordering."""

from __future__ import annotations

from collections import defaultdict

from tracewarden_core.models import Trace, TraceEvent


class EventGraph:
    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self.events: dict[str, TraceEvent] = {e.event_id: e for e in trace.events}
        self.children: dict[str, list[str]] = defaultdict(list)
        for event in trace.events:
            if event.parent_event_id is not None:
                self.children[event.parent_event_id].append(event.event_id)

    def exists(self, event_id: str) -> bool:
        return event_id in self.events

    def get(self, event_id: str) -> TraceEvent | None:
        return self.events.get(event_id)

    def belongs_to_trace(self, event_id: str) -> bool:
        event = self.events.get(event_id)
        return event is not None and event.trace_id == self.trace.trace_id

    def ancestors(self, event_id: str) -> list[str]:
        """Event ids from the parent up to the root, cycle-safe."""
        chain: list[str] = []
        seen: set[str] = set()
        current = self.events.get(event_id)
        while current is not None and current.parent_event_id is not None:
            parent = current.parent_event_id
            if parent in seen:
                break  # malformed cycle; stop rather than loop
            seen.add(parent)
            chain.append(parent)
            current = self.events.get(parent)
        return chain

    def is_ancestor(self, maybe_ancestor: str, of: str) -> bool:
        return maybe_ancestor in self.ancestors(of)

    def orphan_parents(self) -> list[tuple[str, str]]:
        """(child, missing_parent) pairs for parent ids that are not in the trace."""
        return [
            (event.event_id, event.parent_event_id)
            for event in self.trace.events
            if event.parent_event_id is not None and event.parent_event_id not in self.events
        ]

    def ordered(self) -> list[TraceEvent]:
        return sorted(self.trace.events, key=lambda e: (e.timestamp, e.event_id))
