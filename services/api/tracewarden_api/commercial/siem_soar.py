"""SIEM export and SOAR action triggers (outbound security integrations).

A database-free adapter boundary. Tenants point a SIEM collector (generic
HTTPS CEF/text or JSON, e.g. a Splunk HEC, Sentinel/Log Analytics or QRadar
collector) and/or a SOAR orchestrator webhook (e.g. XSOAR/Palo Alto or a generic
playbook runner) at Tracewarden. Events are exported only at or above a
configured severity, carry no raw trace/evidence payload, and are signed and
delivered through the same SSRF-safe, DNS-pinned, no-redirect transport as
tenant webhooks.

Production vendor endpoints, collector/orchestrator tokens, deployment egress
allowlisting (remediation R-4) and live recipient verification are
deployment/ops responsibilities. This module is the tested adapter and the
deterministic local/test path; it is not a verified live vendor integration.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, FrozenSet, Protocol

from tracewarden_api.commercial.webhook_transport import HTTPWebhookTransport
from tracewarden_api.commercial.webhooks import (
    EVENT_HEADER,
    IDEMPOTENCY_HEADER,
    SIGNATURE_HEADER,
    DeliveryRequest,
    DeliveryResponse,
    sign_webhook,
)

#: Least -> most severe; mirrors the security-taxonomy / shared-types order.
SEVERITY_ORDER: tuple[str, ...] = ("info", "low", "medium", "high", "critical")

#: CEF numeric severity (0-10) for the canonical levels.
_CEF_SEVERITY: dict[str, int] = {
    "info": 2,
    "low": 3,
    "medium": 5,
    "high": 8,
    "critical": 10,
}

PRODUCT_VENDOR = "Tracewarden"
PRODUCT_NAME = "SAMURAI"
PRODUCT_VERSION = "1.0"
EXPORT_FORMAT_VERSION = "tracewarden.security-event/v1"

#: Fields an outbound SIEM/SOAR event may carry. Raw trace payloads, tool
#: inputs/outputs, evidence references and redacted content are deliberately
#: NOT in this set, so a caller cannot leak them to an external collector even
#: if a full webhook/event payload is passed to ``from_dict``.
_ALLOWED_EVENT_FIELDS: frozenset[str] = frozenset(
    {
        "event_id",
        "tenant_id",
        "kind",
        "category",
        "severity",
        "title",
        "created_at",
        "trace_id",
        "agent_id",
        "status",
        "evidence_stage",
        "tags",
    }
)


def severity_rank(severity: str | None) -> int:
    value = (severity or "info").strip().lower()
    try:
        return SEVERITY_ORDER.index(value)
    except ValueError:
        return 0


# --- event DTO --------------------------------------------------------------


@dataclass(frozen=True)
class SecurityEvent:
    """A redacted, allowlisted projection of a finding/incident/verification.

    Build via :meth:`from_dict` to guarantee unknown or raw payload fields are
    dropped. The DTO intentionally has no field for raw events, tool I/O,
    evidence content or credentials.
    """

    event_id: str
    tenant_id: str
    kind: str
    severity: str
    title: str
    created_at: str
    category: str | None = None
    trace_id: str | None = None
    agent_id: str | None = None
    status: str | None = None
    evidence_stage: str | None = None
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "tenant_id": self.tenant_id,
            "kind": self.kind,
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "created_at": self.created_at,
            "trace_id": self.trace_id,
            "agent_id": self.agent_id,
            "status": self.status,
            "evidence_stage": self.evidence_stage,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SecurityEvent":
        """Tolerantly map an event payload, keeping only allowlisted fields."""
        clean: dict[str, Any] = {}
        for key in _ALLOWED_EVENT_FIELDS:
            if key not in data or data[key] is None:
                continue
            value = data[key]
            if key == "tags":
                if isinstance(value, str):
                    value = (value,)
                else:
                    try:
                        value = tuple(str(item) for item in value)
                    except TypeError:
                        value = (str(value),)
            else:
                value = str(value)
            clean[key] = value
        tags = clean.pop("tags", ())
        return cls(tags=tags, **clean)  # type: ignore[arg-type]


# --- formatting -------------------------------------------------------------


def _cef_header_escape(value: str | None) -> str:
    text = "" if value is None else str(value)
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r", "\\r").replace("\n", "\\n")


def _cef_ext_escape(value: str | None) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("\\", "\\\\")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("=", "\\=")
    )


def _cef_extensions(event: SecurityEvent) -> str:
    fields: list[tuple[str, str]] = [
        ("externalId", event.event_id),
        ("cat", event.category or event.kind),
        ("cs1Label", "Tenant"),
        ("cs1", event.tenant_id),
        ("cs2Label", "TraceId"),
        ("cs2", event.trace_id or ""),
        ("cs3Label", "AgentId"),
        ("cs3", event.agent_id or ""),
        ("cs4Label", "EvidenceStage"),
        ("cs4", event.evidence_stage or ""),
        ("cs5Label", "Status"),
        ("cs5", event.status or ""),
        ("cs6Label", "Kind"),
        ("cs6", event.kind),
    ]
    try:
        from datetime import datetime

        moment = datetime.fromisoformat(event.created_at.replace("Z", "+00:00"))
        fields.append(("rt", str(int(moment.timestamp() * 1000))))
    except (ValueError, AttributeError):
        pass
    return " ".join(f"{key}={_cef_ext_escape(value)}" for key, value in fields if value)


def format_cef(
    event: SecurityEvent,
    *,
    vendor: str = PRODUCT_VENDOR,
    product: str = PRODUCT_NAME,
    version: str = PRODUCT_VERSION,
) -> str:
    """Render one CEF:0 line for ArcSight/Splunk/Sentinel/QRadar collectors."""
    signature_id = _cef_header_escape(event.category or event.kind)
    name = _cef_header_escape(event.title)
    header = (
        f"CEF:0|{_cef_header_escape(vendor)}|{_cef_header_escape(product)}|"
        f"{_cef_header_escape(version)}|{signature_id}|{name}|"
        f"{_CEF_SEVERITY.get(event.severity.lower(), 0)}|"
    )
    return header + _cef_extensions(event)


def format_json_event(event: SecurityEvent) -> bytes:
    """Render an OCSF-lite/HEC-friendly JSON event (documented subset)."""
    payload = {
        "format": EXPORT_FORMAT_VERSION,
        "product": {"vendor_name": PRODUCT_VENDOR, "name": PRODUCT_NAME, "version": PRODUCT_VERSION},
        **event.to_dict(),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# --- routing / config -------------------------------------------------------


@dataclass(frozen=True)
class SiemRoute:
    """A tenant-configured SIEM collector destination."""

    endpoint_url: str
    sign_secret: str = ""
    auth_token: str | None = None
    min_severity: str = "high"
    format: str = "cef"  # "cef" | "json"
    kinds: FrozenSet[str] | None = None
    enabled: bool = True


def should_export(event: SecurityEvent, route: SiemRoute) -> bool:
    if not route.enabled:
        return False
    if route.kinds is not None and event.kind not in route.kinds:
        return False
    return severity_rank(event.severity) >= severity_rank(route.min_severity)


class _Transport(Protocol):
    def send(self, request: DeliveryRequest, *, timeout: float = 10.0) -> DeliveryResponse: ...


def _idem(prefix: str, event_id: str, url: str) -> str:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{event_id}:{digest}"


def _signed_headers(
    *,
    body: bytes,
    url: str,
    event_id: str,
    idem_key: str,
    event_type: str,
    sign_secret: str,
    auth_token: str | None,
    content_type: str,
    now: int,
) -> dict[str, str]:
    headers: dict[str, str] = {
        "Content-Type": content_type,
        IDEMPOTENCY_HEADER: idem_key,
        EVENT_HEADER: event_id,
        "X-Tracewarden-Event-Type": event_type,
    }
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    if sign_secret:
        headers[SIGNATURE_HEADER] = sign_webhook(sign_secret, now, body)
    return headers


class HttpSiemSink:
    """Delivers filtered security events to a SIEM collector over pinned HTTPS."""

    def __init__(self, transport: _Transport | None = None) -> None:
        self._transport = transport or HTTPWebhookTransport()

    def export(
        self,
        event: SecurityEvent,
        route: SiemRoute,
        *,
        now: int | None = None,
        timeout: float = 10.0,
    ) -> DeliveryResponse | None:
        if not should_export(event, route):
            return None
        moment = now if now is not None else int(time.time())
        if route.format == "json":
            body = format_json_event(event)
            content_type = "application/json"
        else:
            body = format_cef(event).encode("utf-8")
            content_type = "text/plain; charset=utf-8"
        headers = _signed_headers(
            body=body,
            url=route.endpoint_url,
            event_id=event.event_id,
            idem_key=_idem("siem", event.event_id, route.endpoint_url),
            event_type=f"siem.{event.kind}",
            sign_secret=route.sign_secret,
            auth_token=route.auth_token,
            content_type=content_type,
            now=moment,
        )
        request = DeliveryRequest(url=route.endpoint_url, headers=headers, body=body)
        return self._transport.send(request, timeout=timeout)


# --- SOAR triggers ----------------------------------------------------------


@dataclass(frozen=True)
class SoarAction:
    action: str
    event_id: str
    parameters: dict[str, str] = field(default_factory=dict)
    requested_by: str = "tracewarden"
    action_id: str = field(default_factory=lambda: f"act-{uuid.uuid4().hex[:16]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "action": self.action,
            "event_id": self.event_id,
            "requested_by": self.requested_by,
            "parameters": dict(self.parameters),
        }


@dataclass(frozen=True)
class SoarRoute:
    """A tenant-configured SOAR orchestrator webhook and action policy."""

    orchestrator_url: str
    sign_secret: str = ""
    auth_token: str | None = None
    allowed_actions: FrozenSet[str] | None = None
    enabled: bool = True


class HttpSoarClient:
    """Triggers a signed playbook/action on an orchestrator (XSOAR/generic)."""

    def __init__(self, transport: _Transport | None = None) -> None:
        self._transport = transport or HTTPWebhookTransport()

    def invoke(
        self,
        action: SoarAction,
        event: SecurityEvent,
        route: SoarRoute,
        *,
        now: int | None = None,
        timeout: float = 10.0,
    ) -> DeliveryResponse:
        if not route.enabled:
            return DeliveryResponse(status_code=403, body="SOAR route is disabled")
        if route.allowed_actions is not None and action.action not in route.allowed_actions:
            # Policy denial: do not contact the orchestrator.
            return DeliveryResponse(status_code=403, body="action not allowed by SOAR route policy")

        moment = now if now is not None else int(time.time())
        payload = {
            **action.to_dict(),
            "tenant_id": event.tenant_id,
            "severity": event.severity,
            "kind": event.kind,
            "trace_id": event.trace_id,
            "created_at": event.created_at,
        }
        body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        headers = _signed_headers(
            body=body,
            url=route.orchestrator_url,
            event_id=action.event_id,
            idem_key=_idem("soar", action.action_id, route.orchestrator_url),
            event_type=f"soar.{action.action}",
            sign_secret=route.sign_secret,
            auth_token=route.auth_token,
            content_type="application/json",
            now=moment,
        )
        request = DeliveryRequest(url=route.orchestrator_url, headers=headers, body=body)
        return self._transport.send(request, timeout=timeout)


__all__ = [
    "EXPORT_FORMAT_VERSION",
    "PRODUCT_NAME",
    "PRODUCT_VENDOR",
    "SEVERITY_ORDER",
    "HttpSiemSink",
    "HttpSoarClient",
    "SecurityEvent",
    "SiemRoute",
    "SoarAction",
    "SoarRoute",
    "severity_rank",
    "format_cef",
    "format_json_event",
    "should_export",
]
