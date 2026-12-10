"""Challenge intake: schema validation, structural trace integrity, limits.

Structural checks mirror ``validateTrace`` in @tracewarden/shared-types:
unique event ids, resolvable parents, no parent cycles, events belonging
to the enclosing trace, supported schema major version.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError
from tracewarden_core.models import Trace

from tracewarden_miner.errors import ChallengeValidationError, ValidationIssue
from tracewarden_miner.limits import ResourceLimits
from tracewarden_miner.schemas import Challenge
from tracewarden_miner.taxonomy import THREAT_CATEGORY_IDS

SUPPORTED_SCHEMA_MAJORS = frozenset({"1"})
SUPPORTED_PROTOCOL_MAJORS = frozenset({"1"})
ANALYSIS_PROFILES = frozenset({"default", "strict"})


@dataclass(frozen=True)
class ValidatedChallenge:
    challenge: Challenge
    trace: Trace


def _structural_issues(challenge: Challenge) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    trace = challenge.trace
    major = trace.schema_version.split(".")[0] if trace.schema_version else ""
    if major not in SUPPORTED_SCHEMA_MAJORS:
        issues.append(
            ValidationIssue("unsupported_schema_version", f"schema_version {trace.schema_version!r} is not supported")
        )

    ids: set[str] = set()
    for event in trace.events:
        event_id = event.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            issues.append(ValidationIssue("malformed_event", "event missing event_id"))
            continue
        if event.get("trace_id") != trace.trace_id:
            issues.append(
                ValidationIssue(
                    "malformed_event",
                    f"event {event_id} belongs to trace {event.get('trace_id')!r}, not {trace.trace_id!r}",
                    event_id,
                )
            )
        if event_id in ids:
            issues.append(ValidationIssue("duplicate_event_id", f"duplicate event_id {event_id}", event_id))
        ids.add(event_id)

    parents: dict[str, str | None] = {}
    for event in trace.events:
        event_id = event.get("event_id")
        if not isinstance(event_id, str):
            continue
        parent = event.get("parent_event_id")
        parents[event_id] = parent if isinstance(parent, str) else None
        if parents[event_id] is not None and parents[event_id] not in ids:
            issues.append(
                ValidationIssue("invalid_parent", f"event {event_id} references missing parent {parent}", event_id)
            )

    # Cycle detection: walk each parent chain with a bounded visit budget.
    for start in parents:
        seen_path: set[str] = set()
        cursor: str | None = start
        while cursor is not None:
            if cursor in seen_path:
                issues.append(ValidationIssue("cycle", f"parent cycle involving {start}", start))
                break
            seen_path.add(cursor)
            cursor = parents.get(cursor)

    return issues


def validate_challenge(payload: dict[str, object], limits: ResourceLimits) -> ValidatedChallenge:
    """Parse and fully validate a challenge payload, or raise ChallengeValidationError."""
    limits.check_string_fields(payload)
    try:
        challenge = Challenge.model_validate(payload)
    except ValidationError as exc:
        issues = [
            ValidationIssue("malformed_event" if err["loc"] else "malformed_challenge", err["msg"])
            for err in exc.errors()
        ]
        raise ChallengeValidationError("challenge failed schema validation", issues=issues) from exc

    major = challenge.protocol_version.split(".")[0]
    if major not in SUPPORTED_PROTOCOL_MAJORS:
        raise ChallengeValidationError(f"protocol_version {challenge.protocol_version!r} is not supported")

    limits.check_deadline(challenge.deadline_ms)
    limits.check_event_count(len(challenge.trace.events))

    issues = _structural_issues(challenge)
    if issues:
        raise ChallengeValidationError("challenge failed structural validation", issues=issues)

    try:
        trace = Trace.model_validate(challenge.trace.model_dump())
    except ValidationError as exc:
        raise ChallengeValidationError(
            "trace failed schema validation",
            issues=[ValidationIssue("malformed_event", err["msg"]) for err in exc.errors()],
        ) from exc

    return ValidatedChallenge(challenge=challenge, trace=trace)


def validate_categories(categories: list[str]) -> list[str]:
    """Keep only taxonomy ids; unknown categories are miner bugs, not threats."""
    return [c for c in categories if c in THREAT_CATEGORY_IDS]
