"""Canonical in-memory event and the adapter protocol/registry.

Adapters translate one source format (OTLP JSON, structured JSON, an agent
framework's event dicts, MCP tool/permission events) into canonical
:class:`CanonicalEvent` records. An adapter only maps *observable* fields -
it never invents hidden reasoning or fills in content the source did not
carry.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from .codes import IngestionErrorCode, IngestionIssue, issue

#: Event fields that carry untrusted free text; they are the ones redacted and
#: scanned for prompt injection.
TEXT_FIELDS = ("actor", "action", "resource", "permission_context")

#: Data classification labels, ordered from least to most sensitive. Mirrors
#: the TraceEventSchema enum in @tracewarden/shared-types.
CLASSIFICATION_ORDER = ("public", "internal", "confidential", "restricted")


def classification_rank(value: str) -> int:
    try:
        return CLASSIFICATION_ORDER.index(value)
    except ValueError:
        return len(CLASSIFICATION_ORDER)


def max_classification(*values: str) -> str:
    return max(values, key=classification_rank) if values else "internal"


@dataclass
class CanonicalEvent:
    """A normalized event before integrity metadata is attached."""

    event_id: str
    timestamp: datetime
    actor: str
    action: str
    source_system: str
    parent_event_id: str | None = None
    tool: str | None = None
    resource: str | None = None
    permission_context: str | None = None
    input_ref: str | None = None
    output_ref: str | None = None
    execution_result: str = "unknown"
    data_classification: str = "internal"
    integrity_hash: str | None = None
    # Lossless source<->canonical id mapping and any extra provenance.
    original_event_id: str | None = None
    original_parent_id: str | None = None
    source_adapter: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def text_fields(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for name in TEXT_FIELDS:
            value = getattr(self, name)
            if isinstance(value, str) and value:
                out[name] = value
        return out


@dataclass
class AdapterResult:
    events: list[CanonicalEvent]
    trace_id: str | None = None
    source_system: str | None = None
    schema_version: str | None = None
    warnings: list[str] = field(default_factory=list)
    #: Non-fatal issues the adapter wants to surface (e.g. skipped rows).
    issues: list[IngestionIssue] = field(default_factory=list)


@runtime_checkable
class Adapter(Protocol):
    name: str
    description: str
    #: Schema versions (major.minor[.patch] or major) this adapter understands.
    supported_versions: frozenset[str]

    def supports(self, schema_version: str | None) -> bool: ...

    def adapt(self, payload: Any) -> AdapterResult: ...


class AdapterRegistry:
    """Name -> adapter, with a first-class entrypoint for custom adapters."""

    def __init__(self) -> None:
        self._adapters: dict[str, Adapter] = {}

    def register(self, adapter: Adapter) -> None:
        if not getattr(adapter, "name", ""):
            raise ValueError("adapter must define a non-empty name")
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> Adapter:
        try:
            return self._adapters[name]
        except KeyError:
            available = ", ".join(sorted(self._adapters)) or "none"
            from .codes import IngestionFailure

            raise IngestionFailure(
                IngestionErrorCode.UNKNOWN_ADAPTER,
                f"unknown adapter {name!r}; registered adapters: {available}",
            ) from None

    def names(self) -> list[str]:
        return sorted(self._adapters)

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": a.name,
                "description": a.description,
                "supported_versions": sorted(a.supported_versions),
            }
            for a in sorted(self._adapters.values(), key=lambda a: a.name)
        ]

    def __contains__(self, name: object) -> bool:
        return name in self._adapters

    def __len__(self) -> int:
        return len(self._adapters)


AdapterFactory = Callable[[], Adapter]


def default_registry() -> AdapterRegistry:
    """Registry with the built-in adapters."""
    from .adapters.agent_framework import AgentFrameworkAdapter
    from .adapters.otlp import OtlpJsonAdapter
    from .adapters.structured import StructuredJsonAdapter
    from .adapters.tool_permission import ToolPermissionAdapter

    registry = AdapterRegistry()
    for factory in (
        OtlpJsonAdapter,
        StructuredJsonAdapter,
        AgentFrameworkAdapter,
        ToolPermissionAdapter,
    ):
        registry.register(factory())
    return registry


def issue_for(code: IngestionErrorCode, message: str, *, pointer: str | None = None,
              event_id: str | None = None) -> IngestionIssue:
    return issue(code, message, pointer=pointer, event_id=event_id)
