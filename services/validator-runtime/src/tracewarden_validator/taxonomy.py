"""Threat category mirror for use inside Python services.

The canonical taxonomy lives in ``@tracewarden/security-taxonomy``
(TypeScript). This module mirrors the v1 ids; keep it in sync with the
TypeScript source and with the foundry's copy.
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

#: Categories that are only meaningfully claimed about a specific attack family.
MALICIOUS_CATEGORIES: Final[frozenset[str]] = frozenset(THREAT_CATEGORY_IDS)


def is_threat_category(category: str) -> bool:
    return category in DEFAULT_SEVERITY
