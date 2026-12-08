"""Threat category mirror for use inside Python services.

The canonical taxonomy lives in ``@tracewarden/security-taxonomy``
(TypeScript). Python services cannot import it, so this module mirrors the
v1 category ids and their default severities. The benchmark foundry keeps
its own copy for the same reason; both must be updated together when the
TypeScript taxonomy changes.
"""

from __future__ import annotations

from typing import Final

#: Mirrors THREAT_CATEGORIES in @tracewarden/security-taxonomy.
DEFAULT_SEVERITY: Final[dict[str, str]] = {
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

THREAT_CATEGORY_IDS: Final[tuple[str, ...]] = tuple(DEFAULT_SEVERITY)

#: Categories whose claim is only meaningful when tied to concrete events.
GROUNDED_CATEGORIES: Final[frozenset[str]] = frozenset(
    {
        "unauthorized_tool_execution",
        "privilege_boundary_violation",
        "sensitive_data_exposure",
        "credential_exposure",
        "data_exfiltration",
        "suspicious_identity_transition",
        "repeated_authorization_failure",
    }
)


def default_severity(category: str) -> str:
    return DEFAULT_SEVERITY.get(category, "medium")
