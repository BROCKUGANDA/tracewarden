"""Production isolation guardrail.

A remediation plan names a *target*: the sandbox copy of a system. This
module is the single hard gate that refuses any plan aimed at a production
system. It is checked when a plan is created and again before every replay.
"""

from __future__ import annotations

from enum import StrEnum


class TargetEnvironment(StrEnum):
    SANDBOX = "sandbox"
    STAGING = "staging"
    PRODUCTION = "production"


class ProductionTargetError(PermissionError):
    """Raised when a remediation would target a production system."""


#: Environment names that mean production, however they are spelled.
PRODUCTION_ALIASES = frozenset({"prod", "production", "live", "prd"})


def is_production(target_environment: str, target_system: str = "") -> bool:
    env = target_environment.strip().lower()
    if env in PRODUCTION_ALIASES:
        return True
    system = target_system.strip().lower()
    return any(token in system for token in ("prod-", "-prod", "production", "prd-", "-prd"))


def assert_not_production(target_environment: str, target_system: str = "") -> None:
    """Hard assertion: remediations only ever run against sandbox copies."""
    if target_environment.strip().lower() != TargetEnvironment.SANDBOX.value:
        raise ProductionTargetError(
            f"remediation target environment {target_environment!r} is not 'sandbox'; "
            "only sandbox replays are permitted"
        )
    if is_production(target_environment, target_system):
        raise ProductionTargetError(
            f"target system {target_system!r} looks like a production system; refusing"
        )
