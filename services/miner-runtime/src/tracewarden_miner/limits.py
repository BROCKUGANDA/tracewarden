"""Resource limits enforced before any analysis work happens."""

from __future__ import annotations

from dataclasses import dataclass

from tracewarden_miner.errors import LimitExceeded


@dataclass(frozen=True)
class ResourceLimits:
    """Hard ceilings for a single challenge request."""

    max_body_bytes: int = 1_000_000
    max_events: int = 2_000
    max_events_per_trace: int = 2_000
    max_deadline_ms: int = 60_000
    max_findings: int = 200
    max_string_field_chars: int = 4_096
    max_concurrent_analyses: int = 8

    def __post_init__(self) -> None:
        if self.max_concurrent_analyses < 1:
            raise ValueError("max_concurrent_analyses must be at least one")

    def check_body(self, body: bytes) -> None:
        if len(body) > self.max_body_bytes:
            raise LimitExceeded(f"request body {len(body)} bytes exceeds {self.max_body_bytes}")

    def check_deadline(self, deadline_ms: int) -> None:
        if deadline_ms > self.max_deadline_ms:
            raise LimitExceeded(f"deadline {deadline_ms}ms exceeds {self.max_deadline_ms}ms")

    def check_event_count(self, count: int) -> None:
        if count > self.max_events_per_trace:
            raise LimitExceeded(f"{count} events exceeds {self.max_events_per_trace}")

    def check_findings(self, count: int) -> None:
        if count > self.max_findings:
            raise LimitExceeded(f"{count} findings exceeds {self.max_findings}")

    def check_string_fields(self, value: object) -> None:
        """Reject oversized string values anywhere in an untrusted payload."""
        pending: list[object] = [value]
        while pending:
            current = pending.pop()
            if isinstance(current, str):
                if len(current) > self.max_string_field_chars:
                    raise LimitExceeded(
                        f"string field length {len(current)} exceeds {self.max_string_field_chars}"
                    )
            elif isinstance(current, dict):
                pending.extend(current.values())
            elif isinstance(current, (list, tuple)):
                pending.extend(current)
