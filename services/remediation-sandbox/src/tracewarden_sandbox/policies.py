"""Policy Library: versioned policy definitions referenced by findings'
``policy_reference`` and enforced during replay.

Definitions are plain JSON files. ``PolicyLibrary.load`` validates each one
and indexes it by ``policy_id@version`` so a replay can resolve exactly the
version a finding cited.
"""

from __future__ import annotations

import json
from pathlib import Path

from tracewarden_sandbox.policy import Policy

DEFAULT_LIBRARY_DIR = Path(__file__).resolve().parent / "policy_library"


class PolicyNotFound(KeyError):
    pass


class PolicyLibrary:
    def __init__(self, policies: dict[str, Policy] | None = None) -> None:
        self._policies: dict[str, Policy] = policies or {}

    @classmethod
    def load(cls, directory: Path | None = None) -> "PolicyLibrary":
        directory = directory or DEFAULT_LIBRARY_DIR
        policies: dict[str, Policy] = {}
        for path in sorted(directory.glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            policy = Policy.model_validate(raw)
            policies[cls._key(policy.policy_id, policy.version)] = policy
        return cls(policies)

    @staticmethod
    def _key(policy_id: str, version: str) -> str:
        return f"{policy_id}@{version}"

    def add(self, policy: Policy) -> None:
        self._policies[self._key(policy.policy_id, policy.version)] = policy

    def versions(self, policy_id: str) -> list[str]:
        return sorted(k.split("@", 1)[1] for k in self._policies if k.split("@", 1)[0] == policy_id)

    def get(self, policy_id: str, version: str | None = None) -> Policy:
        """Resolve a policy; without a version, the highest available version."""
        if version is None:
            available = self.versions(policy_id)
            if not available:
                raise PolicyNotFound(f"no policy {policy_id!r} in the library")
            version = available[-1]
        key = self._key(policy_id, version)
        if key not in self._policies:
            raise PolicyNotFound(f"policy {key!r} not found")
        return self._policies[key]

    def resolve_reference(self, reference: str) -> Policy:
        """Resolve ``policy_id`` or ``policy_id@version`` (finding.policy_reference)."""
        if "@" in reference:
            policy_id, version = reference.split("@", 1)
            return self.get(policy_id, version)
        return self.get(reference)

    def __len__(self) -> int:
        return len(self._policies)
