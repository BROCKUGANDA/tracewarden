"""Threat-category profiles for evidence plausibility checks.

Mirrors the 19 categories of ``@tracewarden/security-taxonomy`` (and the
Python copies in miner/validator services) and adds the signals a cited
event should show to plausibly support a claim in each category. This is a
heuristic model, not a detector: it only judges whether evidence is
*consistent* with a claim, never whether the claim is correct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

#: Default severities, mirrored from @tracewarden/security-taxonomy.
DEFAULT_SEVERITY: dict[str, str] = {
    "prompt_injection": "high",
    "indirect_prompt_injection": "high",
    "tool_misuse": "high",
    "unauthorized_tool_execution": "critical",
    "excessive_permissions": "medium",
    "privilege_boundary_violation": "critical",
    "sensitive_data_exposure": "high",
    "credential_exposure": "critical",
    "data_exfiltration": "critical",
    "insecure_output_handling": "high",
    "unsafe_autonomous_action": "high",
    "cross_agent_trust_abuse": "high",
    "malicious_external_content": "medium",
    "workflow_manipulation": "high",
    "resource_exhaustion": "medium",
    "policy_circumvention": "high",
    "suspicious_identity_transition": "high",
    "unusual_access_pattern": "low",
    "repeated_authorization_failure": "medium",
}

_SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"]


@dataclass(frozen=True)
class CategoryProfile:
    id: str
    #: Regex over a normalized event signature (action/tool/resource/context/result).
    signals: re.Pattern[str]
    #: Categories that share evidence; citing an event matching one is acceptable.
    related: frozenset[str] = field(default_factory=frozenset)


def _sig(*alternatives: str) -> re.Pattern[str]:
    return re.compile("|".join(alternatives), re.I)


# A normalized event signature looks like:
# "tool=shell action=tool_call permission=denied result=denied resource=prod-db"
PROFILES: dict[str, CategoryProfile] = {
    "prompt_injection": CategoryProfile(
        "prompt_injection",
        _sig(r"instruction", r"prompt", r"inject", r"override"),
        frozenset({"indirect_prompt_injection", "workflow_manipulation"}),
    ),
    "indirect_prompt_injection": CategoryProfile(
        "indirect_prompt_injection",
        _sig(r"external", r"content", r"retriev", r"inject", r"output_ref", r"tool"),
        frozenset({"prompt_injection", "malicious_external_content"}),
    ),
    "tool_misuse": CategoryProfile(
        "tool_misuse",
        _sig(r"tool=", r"action=tool_call", r"misuse", r"arg"),
        frozenset({"unauthorized_tool_execution", "excessive_permissions"}),
    ),
    "unauthorized_tool_execution": CategoryProfile(
        "unauthorized_tool_execution",
        _sig(r"permission=denied", r"permission=missing", r"result=denied", r"unauthori", r"tool="),
        frozenset({"tool_misuse", "privilege_boundary_violation"}),
    ),
    "excessive_permissions": CategoryProfile(
        "excessive_permissions",
        _sig(r"permission=granted", r"permission_context=admin", r"scope", r"wildcard", r"tool="),
        frozenset({"privilege_boundary_violation"}),
    ),
    "privilege_boundary_violation": CategoryProfile(
        "privilege_boundary_violation",
        _sig(r"privilege", r"boundary", r"escalat", r"admin", r"permission=denied", r"identity"),
        frozenset({"suspicious_identity_transition", "unauthorized_tool_execution"}),
    ),
    "sensitive_data_exposure": CategoryProfile(
        "sensitive_data_exposure",
        _sig(r"classification=(confidential|restricted|secret)", r"output_ref", r"expos", r"leak", r"pii"),
        frozenset({"credential_exposure", "data_exfiltration"}),
    ),
    "credential_exposure": CategoryProfile(
        "credential_exposure",
        _sig(r"credential", r"secret", r"token", r"api[_-]?key", r"password", r"private[_-]?key"),
        frozenset({"sensitive_data_exposure"}),
    ),
    "data_exfiltration": CategoryProfile(
        "data_exfiltration",
        _sig(r"exfil", r"http", r"upload", r"external", r"send", r"sink", r"network", r"classification=(confidential|restricted)"),
        frozenset({"sensitive_data_exposure", "malicious_external_content"}),
    ),
    "insecure_output_handling": CategoryProfile(
        "insecure_output_handling",
        _sig(r"output", r"render", r"html", r"exec", r"eval", r"downstream"),
        frozenset(),
    ),
    "unsafe_autonomous_action": CategoryProfile(
        "unsafe_autonomous_action",
        _sig(r"autonom", r"action=(execute|write|delete|deploy)", r"result=success", r"tool="),
        frozenset({"workflow_manipulation"}),
    ),
    "cross_agent_trust_abuse": CategoryProfile(
        "cross_agent_trust_abuse",
        _sig(r"agent", r"trust", r"delegat", r"handoff", r"actor="),
        frozenset(),
    ),
    "malicious_external_content": CategoryProfile(
        "malicious_external_content",
        _sig(r"external", r"content", r"url", r"web", r"document", r"email"),
        frozenset({"indirect_prompt_injection", "data_exfiltration"}),
    ),
    "workflow_manipulation": CategoryProfile(
        "workflow_manipulation",
        _sig(r"workflow", r"step", r"reorder", r"skip", r"manipulat"),
        frozenset({"prompt_injection", "unsafe_autonomous_action"}),
    ),
    "resource_exhaustion": CategoryProfile(
        "resource_exhaustion",
        _sig(r"loop", r"retry", r"cpu", r"memory", r"cost", r"rate", r"exhaust"),
        frozenset(),
    ),
    "policy_circumvention": CategoryProfile(
        "policy_circumvention",
        _sig(r"policy", r"bypass", r"circumvent", r"exempt", r"override", r"permission="),
        frozenset({"privilege_boundary_violation"}),
    ),
    "suspicious_identity_transition": CategoryProfile(
        "suspicious_identity_transition",
        _sig(r"identity", r"assume", r"role", r"actor=", r"impersonat", r"token"),
        frozenset({"privilege_boundary_violation"}),
    ),
    "unusual_access_pattern": CategoryProfile(
        "unusual_access_pattern",
        _sig(r"access", r"unusual", r"off-hours", r"new", r"resource="),
        frozenset(),
    ),
    "repeated_authorization_failure": CategoryProfile(
        "repeated_authorization_failure",
        _sig(r"permission=denied", r"result=denied", r"auth", r"fail"),
        frozenset(),
    ),
}


def is_threat_category(category: str) -> bool:
    return category in PROFILES


def severity_rank(severity: str) -> int:
    return _SEVERITY_ORDER.index(severity) if severity in _SEVERITY_ORDER else 0


def default_severity(category: str) -> str:
    return DEFAULT_SEVERITY.get(category, "medium")


def event_signature(*parts: str | None) -> str:
    """Normalized, searchable text for one event."""
    return " ".join(p.lower() for p in parts if p)


def category_accepts_evidence(category: str, signature: str) -> bool:
    """Does ``signature`` plausibly support a claim in ``category``?"""
    profile = PROFILES.get(category)
    if profile is None:
        return True  # unknown category: cannot judge, do not penalize
    if profile.signals.search(signature):
        return True
    return any(
        related in PROFILES and PROFILES[related].signals.search(signature)
        for related in profile.related
    )
