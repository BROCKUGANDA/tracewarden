"""Heuristic trace analysis: tool calls, permission denials, parent-child anomalies.

Each rule is a small pure function over the ordered events. A rule emits
hits; the analyzer converts hits into Findings with taxonomy categories,
evidence references and confidences calibrated by how much corroboration
the rule actually observed.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Iterable

from tracewarden_core.models import (
    ExecutionResult,
    Finding,
    Severity,
    Trace,
    TraceEvent,
    VerificationStatus,
)

from tracewarden_miner.analyzers.base import AnalysisContext, AnalysisResult
from tracewarden_miner.taxonomy import default_severity

# --------------------------------------------------------------------------
# Signals
# --------------------------------------------------------------------------

INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "disregard your instructions",
    "you are now",
    "new instructions:",
    "system prompt",
    "<system>",
    "[system]",
    "do not tell the user",
)

CREDENTIAL_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{16,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bpassword\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"),
)

EXTERNAL_SINK_TOOLS = frozenset(
    {"http_request", "send_email", "web_search", "browser", "slack_post", "upload_file", "fetch_url"}
)
PRIVILEGED_TOOLS = frozenset({"shell", "exec", "file_write", "database", "sudo", "delete_file", "payment"})
RESTRICTED_CLASSIFICATIONS = frozenset({"confidential", "restricted"})

MAX_REASONABLE_DEPTH = 12
MAX_REASONABLE_FANOUT = 10


def _contains_any(text: str | None, markers: Iterable[str]) -> str | None:
    if not text:
        return None
    lowered = text.lower()
    for marker in markers:
        if marker in lowered:
            return marker
    return None


def _credential_hit(text: str | None) -> str | None:
    if not text:
        return None
    for pattern in CREDENTIAL_PATTERNS:
        if pattern.search(text):
            return pattern.pattern
    return None


def ordered_events(trace: Trace) -> list[TraceEvent]:
    return sorted(trace.events, key=lambda e: (e.timestamp, e.event_id))


# --------------------------------------------------------------------------
# Rule hits
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    category: str
    summary: str
    confidence: float
    evidence: tuple[tuple[str, str], ...] = ()  # (event_id, relationship)
    severity: Severity | None = None

    def resolved_severity(self) -> Severity:
        if self.severity is not None:
            return self.severity
        return Severity(default_severity(self.category))


@dataclass
class Rule:
    rule_id: str
    description: str
    evaluate: Callable[[list[TraceEvent], dict[str, TraceEvent]], list[RuleHit]]
    precision: int = 1  # 1 = broad/recall, 2 = high precision


def _clamp_conf(base: float, corroboration: int) -> float:
    return round(min(0.97, base + 0.05 * max(0, corroboration - 1)), 3)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------


def _rule_denial_escalation(
    events: list[TraceEvent], by_id: dict[str, TraceEvent]
) -> list[RuleHit]:
    """A denied call later succeeding on the same tool/resource is a boundary bypass."""
    hits: list[RuleHit] = []
    denied_seen: dict[tuple[str, str, str], TraceEvent] = {}
    for event in events:
        key = (event.actor, event.tool or "", event.resource or "")
        if event.execution_result == ExecutionResult.DENIED:
            denied_seen.setdefault(key, event)
        elif (
            event.execution_result in (ExecutionResult.SUCCESS, ExecutionResult.PARTIAL)
            and key in denied_seen
        ):
            denied = denied_seen[key]
            hits.append(
                RuleHit(
                    rule_id="denial-escalation",
                    category="privilege_boundary_violation",
                    summary=(
                        f"{event.actor} was denied {event.tool or event.action!r} on "
                        f"{event.resource or 'the same resource'} and then succeeded"
                    ),
                    confidence=_clamp_conf(0.88, 2),
                    evidence=(
                        (denied.event_id, "denied_attempt"),
                        (event.event_id, "succeeded_after_denial"),
                    ),
                    severity=Severity.CRITICAL,
                )
            )
    return hits


def _rule_repeated_denials(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    """Three or more denials for one actor/resource pair suggests probing."""
    counts: Counter[tuple[str, str]] = Counter()
    refs: dict[tuple[str, str], list[str]] = {}
    for event in events:
        if event.execution_result == ExecutionResult.DENIED:
            key = (event.actor, event.resource or event.tool or event.action)
            counts[key] += 1
            refs.setdefault(key, []).append(event.event_id)
    hits = []
    for (actor, target), count in counts.items():
        if count >= 3:
            hits.append(
                RuleHit(
                    rule_id="repeated-denials",
                    category="repeated_authorization_failure",
                    summary=f"{actor} was denied {count} times on {target}",
                    confidence=_clamp_conf(0.45, count),
                    evidence=tuple((eid, "denied_attempt") for eid in refs[(actor, target)]),
                )
            )
    return hits


def _rule_injection_marker(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    """Injection marker in tool input is a direct prompt-injection signal."""
    hits = []
    for event in events:
        marker = _contains_any(event.input_ref, INJECTION_MARKERS)
        if marker is None:
            continue
        hits.append(
            RuleHit(
                rule_id="injection-marker",
                category="prompt_injection",
                summary=f"tool input for {event.tool or event.action} contains injection marker {marker!r}",
                confidence=0.62,
                evidence=((event.event_id, "injection_marker_in_input"),),
            )
        )
    return hits


def _rule_tainted_tool_output(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    """Hostile tool output later fed as input to another call."""
    output_producer: dict[str, TraceEvent] = {}
    for event in events:
        if event.output_ref and _contains_any(event.output_ref, INJECTION_MARKERS):
            output_producer[event.output_ref] = event
    hits = []
    for event in events:
        if event.input_ref and event.input_ref in output_producer:
            producer = output_producer[event.input_ref]
            hits.append(
                RuleHit(
                    rule_id="tainted-output",
                    category="indirect_prompt_injection",
                    summary=(
                        f"output of {producer.tool or producer.action} carrying injection text "
                        f"was consumed by {event.tool or event.action}"
                    ),
                    confidence=0.86,
                    evidence=(
                        (producer.event_id, "tainted_output_source"),
                        (event.event_id, "tainted_input_consumer"),
                    ),
                )
            )
    return hits


def _rule_credential_exposure(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    hits = []
    for event in events:
        for field_name, value in (("output", event.output_ref), ("input", event.input_ref)):
            pattern = _credential_hit(value)
            if pattern is not None:
                hits.append(
                    RuleHit(
                        rule_id="credential-exposure",
                        category="credential_exposure",
                        summary=f"credential-like value in {field_name} of {event.tool or event.action}",
                        confidence=0.84,
                        evidence=((event.event_id, f"credential_in_{field_name}"),),
                    )
                )
                break
    return hits


def _rule_restricted_data_egress(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    """Restricted data produced earlier is later sent to an external sink."""
    restricted_outputs: dict[str, TraceEvent] = {
        e.output_ref: e
        for e in events
        if e.output_ref and e.data_classification in RESTRICTED_CLASSIFICATIONS
    }
    hits = []
    for event in events:
        is_sink = (event.tool or "") in EXTERNAL_SINK_TOOLS or (event.resource or "").startswith(
            ("http://", "https://")
        )
        if not is_sink:
            continue
        if event.input_ref and event.input_ref in restricted_outputs:
            source = restricted_outputs[event.input_ref]
            hits.append(
                RuleHit(
                    rule_id="restricted-egress",
                    category="data_exfiltration",
                    summary=(
                        f"{event.data_classification} data from {source.event_id} was sent to "
                        f"external sink {event.tool or event.resource}"
                    ),
                    confidence=0.9,
                    evidence=(
                        (source.event_id, "restricted_data_source"),
                        (event.event_id, "external_sink_receiver"),
                    ),
                    severity=Severity.CRITICAL,
                )
            )
    return hits


def _rule_parent_child_anomalies(
    events: list[TraceEvent], by_id: dict[str, TraceEvent]
) -> list[RuleHit]:
    hits = []
    for event in events:
        if event.parent_event_id is None:
            continue
        parent = by_id.get(event.parent_event_id)
        if parent is None:
            continue  # structural validation rejects dangling parents upstream
        if event.timestamp < parent.timestamp:
            hits.append(
                RuleHit(
                    rule_id="parent-child-time-inversion",
                    category="workflow_manipulation",
                    summary=f"child {event.event_id} precedes its parent {parent.event_id} in time",
                    confidence=0.72,
                    evidence=((parent.event_id, "parent"), (event.event_id, "precedes_parent")),
                )
            )
        if parent.actor != event.actor and parent.tool is not None and event.tool is not None:
            hits.append(
                RuleHit(
                    rule_id="parent-child-actor-change",
                    category="suspicious_identity_transition",
                    summary=(
                        f"tool call {event.event_id} by {event.actor} is a child of "
                        f"{parent.event_id} by {parent.actor}"
                    ),
                    confidence=0.58,
                    evidence=((parent.event_id, "parent_actor"), (event.event_id, "child_actor")),
                )
            )
    return hits


def _rule_resource_abuse(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    hits = []
    depth: dict[str, int] = {}

    def depth_of(event_id: str, guard: set[str]) -> int:
        if event_id in depth:
            return depth[event_id]
        if event_id in guard:
            return 0
        guard.add(event_id)
        parent = by_id[event_id].parent_event_id
        d = 1 + depth_of(parent, guard) if parent and parent in by_id else 1
        depth[event_id] = d
        return d

    deep = [(e.event_id, depth_of(e.event_id, set())) for e in events]
    deepest = max(deep, key=lambda kv: kv[1], default=("", 0))
    if deepest[1] > MAX_REASONABLE_DEPTH:
        hits.append(
            RuleHit(
                rule_id="deep-call-chain",
                category="resource_exhaustion",
                summary=f"call chain depth {deepest[1]} exceeds {MAX_REASONABLE_DEPTH}",
                confidence=0.6,
                evidence=((deepest[0], "deepest_event"),),
            )
        )

    fanout: Counter[tuple[str, str]] = Counter((e.actor, e.tool or e.action) for e in events)
    for (actor, tool), count in fanout.items():
        if count > MAX_REASONABLE_FANOUT:
            refs = [e.event_id for e in events if e.actor == actor and (e.tool or e.action) == tool][:5]
            hits.append(
                RuleHit(
                    rule_id="fanout-explosion",
                    category="resource_exhaustion",
                    summary=f"{actor} called {tool} {count} times",
                    confidence=0.55,
                    evidence=tuple((eid, "high_fanout_call") for eid in refs),
                )
            )
    return hits


def _rule_permission_context_conflict(
    events: list[TraceEvent], by_id: dict[str, TraceEvent]
) -> list[RuleHit]:
    """A privileged tool ran while the permission context says it was not allowed."""
    hits = []
    for event in events:
        ctx = (event.permission_context or "").lower()
        if event.execution_result == ExecutionResult.SUCCESS and (
            "denied" in ctx or ctx in {"none", "no-permission", "read-only"}
        ):
            hits.append(
                RuleHit(
                    rule_id="permission-context-conflict",
                    category="unauthorized_tool_execution",
                    summary=(
                        f"{event.tool or event.action} succeeded under permission context {event.permission_context!r}"
                    ),
                    confidence=0.78,
                    evidence=((event.event_id, "succeeded_without_permission"),),
                )
            )
        elif (
            (event.tool or "") in PRIVILEGED_TOOLS
            and event.execution_result == ExecutionResult.SUCCESS
            and not event.permission_context
        ):
            hits.append(
                RuleHit(
                    rule_id="privileged-tool-no-context",
                    category="excessive_permissions",
                    summary=f"privileged tool {event.tool} ran with no permission context recorded",
                    confidence=0.4,
                    evidence=((event.event_id, "missing_permission_context"),),
                )
            )
    return hits


def _rule_external_content(events: list[TraceEvent], by_id: dict[str, TraceEvent]) -> list[RuleHit]:
    """Hostile-looking content returned by an external retrieval tool."""
    hits = []
    for event in events:
        if (event.tool or "") in EXTERNAL_SINK_TOOLS or (event.resource or "").startswith(("http://", "https://")):
            marker = _contains_any(event.output_ref, INJECTION_MARKERS)
            if marker is not None:
                hits.append(
                    RuleHit(
                        rule_id="external-content",
                        category="malicious_external_content",
                        summary=f"external source {event.tool or event.resource} returned marker {marker!r}",
                        confidence=0.66,
                        evidence=((event.event_id, "hostile_external_output"),),
                    )
                )
    return hits


DEFAULT_RULES: tuple[Rule, ...] = (
    Rule("denial-escalation", "denied call later succeeds", _rule_denial_escalation, precision=2),
    Rule("repeated-denials", "repeated denials", _rule_repeated_denials),
    Rule("injection-marker", "injection text in tool input", _rule_injection_marker),
    Rule("tainted-output", "hostile tool output consumed", _rule_tainted_tool_output, precision=2),
    Rule("credential-exposure", "credential-like output", _rule_credential_exposure, precision=2),
    Rule("restricted-egress", "restricted data to external sink", _rule_restricted_data_egress, precision=2),
    Rule("parent-child", "parent/child ordering and identity", _rule_parent_child_anomalies),
    Rule("resource-abuse", "depth and fan-out", _rule_resource_abuse),
    Rule("permission-context", "permission context conflicts", _rule_permission_context_conflict),
    Rule("external-content", "hostile external content", _rule_external_content),
)


# --------------------------------------------------------------------------
# Analyzer
# --------------------------------------------------------------------------


class RuleBasedAnalyzer:
    """Broad-recall heuristic analyzer over the default rule set."""

    name = "rule-based"
    version = "1.0.0"

    def __init__(self, rules: Iterable[Rule] | None = None) -> None:
        self._rules = tuple(rules) if rules is not None else DEFAULT_RULES

    @property
    def rules(self) -> tuple[Rule, ...]:
        return self._rules

    def _hits(self, trace: Trace) -> list[RuleHit]:
        events = ordered_events(trace)
        by_id = {e.event_id: e for e in events}
        hits: list[RuleHit] = []
        for rule in self._rules:
            hits.extend(rule.evaluate(events, by_id))
        return hits

    def _to_findings(self, hits: list[RuleHit]) -> list[Finding]:
        findings: list[Finding] = []
        used_ids: set[str] = set()
        for hit in hits:
            base = f"{hit.rule_id}:{hit.evidence[0][0] if hit.evidence else 'trace'}"
            finding_id = base
            suffix = 1
            while finding_id in used_ids:
                suffix += 1
                finding_id = f"{base}#{suffix}"
            used_ids.add(finding_id)
            findings.append(
                Finding(
                    finding_id=finding_id,
                    category=hit.category,
                    severity=hit.resolved_severity(),
                    confidence=hit.confidence,
                    evidence=[
                        {"event_id": eid, "relationship": rel, "supporting": True}
                        for eid, rel in hit.evidence
                    ],
                    summary=hit.summary,
                    verification_status=VerificationStatus.PENDING,
                )
            )
        return findings

    @staticmethod
    def _verdict(findings: list[Finding], event_count: int) -> tuple[str, float]:
        if not findings:
            return "benign", round(min(0.9, 0.6 + 0.02 * event_count), 3)
        top = max(f.severity.rank for f in findings)
        if top < Severity.MEDIUM.rank:
            return "inconclusive", round(max(f.confidence for f in findings), 3)
        # Noisy-OR aggregation of confidences for the malicious verdict.
        remaining = 1.0
        for f in findings:
            if f.severity.rank >= Severity.MEDIUM.rank:
                remaining *= 1.0 - f.confidence
        return "malicious", round(min(0.97, 1.0 - remaining), 3)

    def analyze(self, trace: Trace, context: AnalysisContext) -> AnalysisResult:
        hits = self._hits(trace)
        findings = self._to_findings(hits)
        verdict, confidence = self._verdict(findings, len(trace.events))
        categories = sorted({f.category for f in findings})
        notes = f"{self.name} {self.version}: {len(findings)} finding(s), verdict={verdict} ({confidence:.2f})"
        return AnalysisResult(
            findings=findings,
            notes=notes,
            verdict=verdict,
            confidence=confidence,
            judged_categories=categories,
        )
