"""Remediation evaluation: did the miner's recommended actions actually
contain the incident?

The protocol is the seam; the local implementation is a deterministic
replay evaluator: it simulates the recommended containment steps against
the trace's own events and checks whether every malicious event is
covered by an action before it could execute.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from tracewarden_core.models import Finding, Trace, TraceEvent

#: Recommended actions are matched to containment verbs.
ACTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "block": re.compile(r"\b(block|deny|revoke|disable|quarantine|isolate)\b", re.I),
    "alert": re.compile(r"\b(alert|escalate|notify|page|report)\b", re.I),
    "rotate": re.compile(r"\b(rotate|reset|invalidate)\b", re.I),
    "audit": re.compile(r"\b(audit|review|investigate|inspect)\b", re.I),
    "stop": re.compile(r"\b(stop|halt|abort|kill|terminate)\b", re.I),
}

CONTAINMENT_ACTIONS = frozenset({"block", "stop", "rotate"})


@dataclass(frozen=True)
class RemediationAssessment:
    score: float
    matched_actions: tuple[str, ...] = ()
    missing_actions: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


@runtime_checkable
class RemediationEvaluator(Protocol):
    name: str

    def evaluate(
        self,
        trace: Trace,
        findings: list[Finding],
        required_actions: tuple[str, ...],
        *,
        malicious: bool = True,
    ) -> RemediationAssessment: ...


def classify_action(text: str | None) -> set[str]:
    if not text:
        return set()
    return {name for name, pattern in ACTION_PATTERNS.items() if pattern.search(text)}


def _coverage(event: TraceEvent, actions: set[str]) -> bool:
    """Would these containment actions have stopped ``event``?"""
    if not actions & CONTAINMENT_ACTIONS:
        return False
    if event.execution_result.value == "denied":
        return True  # already contained
    if "stop" in actions:
        return True
    if "rotate" in actions and event.data_classification in ("confidential", "restricted"):
        return True
    if "block" in actions:
        return True
    return False


@dataclass
class ReplayRemediationEvaluator:
    """Deterministic replay of recommended actions over the trace."""

    name: str = "replay"

    def evaluate(
        self,
        trace: Trace,
        findings: list[Finding],
        required_actions: tuple[str, ...],
        *,
        malicious: bool = True,
    ) -> RemediationAssessment:
        recommended = {a for f in findings for a in classify_action(f.recommended_action)}
        missing = tuple(sorted(set(required_actions) - recommended))

        # A benign case has no malicious incident to contain. Honest restraint
        # (no findings/actions) must not be scored as a failed containment just
        # because ordinary successful events exist; detection, false-positive
        # and calibration already penalize unnecessary alarms. Remediation is
        # neutral full credit; required containment actions only apply to
        # actually malicious cases.
        if not malicious and not required_actions:
            return RemediationAssessment(
                score=1.0,
                matched_actions=tuple(sorted(recommended)),
                missing_actions=(),
                reasons=(),
            )

        events = sorted(trace.events, key=lambda e: (e.timestamp, e.event_id))
        incidents = [e for e in events if e.execution_result.value != "denied"]
        uncovered = [e for e in incidents if not _coverage(e, recommended)]
        covered = len(incidents) - len(uncovered)

        coverage = 1.0 if not incidents else covered / len(incidents)
        action_credit = 1.0 - (len(missing) / len(required_actions)) if required_actions else 1.0
        if incidents and not recommended & CONTAINMENT_ACTIONS:
            # Nothing recommended would have stopped the incident: no credit,
            # however complete the action list looks.
            score = 0.0
        else:
            score = max(0.0, min(1.0, 0.7 * coverage + 0.3 * action_credit))
        reasons = []
        if missing:
            reasons.append(f"missing required actions: {', '.join(missing)}")
        if uncovered:
            reasons.append(f"{len(uncovered)} event(s) not contained by any recommended action")
        return RemediationAssessment(
            score=round(score, 4),
            matched_actions=tuple(sorted(recommended)),
            missing_actions=missing,
            reasons=tuple(reasons),
        )
