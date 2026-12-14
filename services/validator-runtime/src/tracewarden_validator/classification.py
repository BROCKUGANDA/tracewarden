"""Dispatch classification ceiling.

The validator benchmark loop evaluates *synthetic* cases and may include
events tagged ``restricted`` (for example a simulated data-leak attack). Those
are fake fixtures exercising detection, not real customer secrets, so the
local/shared-secret benchmark runtime is permissive by default.

The open-subnet data-minimization boundary is different: restricted or
quarantined *customer* content must never be sent to public miners. When that
path is enabled, deployments arm a tighter ``dispatch_max_classification``
(typically ``confidential``); any trace above the ceiling is held for private
processing instead of being dispatched. Unknown labels fail closed (treated
as more sensitive than ``restricted``).

The four labels mirror the canonical order in the ingestion service and the
shared TypeScript contracts; they are a stable cross-service vocabulary.
"""

from __future__ import annotations

from tracewarden_core.models import Trace

#: Least -> most sensitive.
CLASSIFICATION_ORDER: tuple[str, ...] = ("public", "internal", "confidential", "restricted")

_UNKNOWN_RANK = len(CLASSIFICATION_ORDER)


def classification_rank(value: str | None) -> int:
    """Return the sensitivity rank; unknown/empty labels fail safe (high)."""
    label = (value or "internal").strip().lower()
    try:
        return CLASSIFICATION_ORDER.index(label)
    except ValueError:
        return _UNKNOWN_RANK


def trace_max_rank(trace: Trace) -> int:
    """Highest sensitivity rank across events; unknown labels fail high."""
    rank = 0
    for event in trace.events:
        label = (getattr(event, "data_classification", None) or "internal").strip().lower()
        rank = max(rank, classification_rank(label))
    return rank


def trace_max_classification(trace: Trace) -> str:
    """Highest classification label for display (raw token if unrecognized)."""
    highest_label = CLASSIFICATION_ORDER[0]
    highest_rank = 0
    for event in trace.events:
        label = (getattr(event, "data_classification", None) or "internal").strip().lower()
        event_rank = classification_rank(label)
        if event_rank > highest_rank:
            highest_rank = event_rank
            highest_label = (
                label if event_rank >= _UNKNOWN_RANK else CLASSIFICATION_ORDER[event_rank]
            )
    return highest_label


def dispatch_allowed(trace: Trace, ceiling: str) -> bool:
    """True when the trace may be sent to miners under ``ceiling``.

    Ranks are compared directly so an unrecognized label (rank above
    ``restricted``) fails closed against every normal ceiling.
    """
    return trace_max_rank(trace) <= classification_rank(ceiling)
