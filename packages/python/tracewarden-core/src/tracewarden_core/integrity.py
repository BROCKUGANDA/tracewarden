"""Canonical integrity hashes for normalized trace events.

These hashes detect changes after receipt; they do not prove an event was
truthful before TRACEWARDEN received it.
"""

from __future__ import annotations

import hashlib
import json

from tracewarden_core.models import TraceEvent


def event_integrity_hash(event: TraceEvent) -> str:
    payload = event.model_dump(mode="json", exclude={"integrity_hash"})
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_event_integrity_hash(event: TraceEvent) -> bool:
    return event.integrity_hash == event_integrity_hash(event)
