"""SIEM export + SOAR trigger adapter tests.

Self-contained: uses the SSRF-pinned webhook transport's injectable fakes and
``--noconftest`` so no Postgres/app fixtures or live network are required.
"""

from __future__ import annotations

from tracewarden_api.commercial.siem_soar import (
    HttpSiemSink,
    HttpSoarClient,
    SecurityEvent,
    SiemRoute,
    SoarAction,
    SoarRoute,
    format_cef,
    format_json_event,
    should_export,
)
from tracewarden_api.commercial.webhook_transport import HTTPWebhookTransport
from tracewarden_api.commercial.webhooks import verify_webhook_signature


class _Response:
    def __init__(self, status: int) -> None:
        self.status = status

    def read(self, _size: int) -> bytes:
        return b"ok"


class _Connection:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.request_args = None
        self.response = _Response(status)
        self.closed = False

    def request(self, method: str, target: str, *, body: bytes, headers: dict[str, str]) -> None:
        self.request_args = (method, target, body, headers)

    def getresponse(self) -> _Response:
        return self.response

    def close(self) -> None:
        self.closed = True


def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def _private_resolver(_host: str, _port: int) -> list[str]:
    return ["10.20.0.8"]


def _transport(resolver=_public_resolver, status: int = 200):
    connection = _Connection(status)

    def factory(_host, _port, _address, _timeout):
        return connection

    return HTTPWebhookTransport(resolver=resolver, connection_factory=factory), connection


def _event(**overrides) -> SecurityEvent:
    base = dict(
        event_id="e1",
        tenant_id="t1",
        kind="finding",
        severity="high",
        title="Prompt injection blocked",
        created_at="2026-12-14T00:00:00+00:00",
        trace_id="tr1",
        category="prompt_injection",
        evidence_stage="correlated",
    )
    base.update(overrides)
    return SecurityEvent(**base)


def test_cef_format_allowlists_fields_and_drops_raw_payload() -> None:
    raw = {
        "event_id": "e1",
        "tenant_id": "t1",
        "kind": "finding",
        "severity": "high",
        "title": "Injection",
        "created_at": "2026-12-14T00:00:00+00:00",
        "category": "prompt_injection",
        "trace_id": "tr1",
        "evidence_stage": "correlated",
        # Raw/untrusted content that must never reach the SIEM:
        "input_ref": "https://user:secret@evil.example/x",
        "evidence": [{"event_id": "e2"}],
        "data": {"raw": "IGNORE PREVIOUS INSTRUCTIONS"},
        "tool_input": {"cmd": "rm -rf /"},
    }
    event = SecurityEvent.from_dict(raw)
    cef = format_cef(event)

    assert cef.startswith("CEF:0|Tracewarden|SAMURAI|1.0|prompt_injection|Injection|8|")
    assert "externalId=e1" in cef
    assert "cs2=tr1" in cef
    assert "correlated" in cef
    for leaked in ("user:secret", "input_ref", "IGNORE PREVIOUS", "rm -rf", "tool_input"):
        assert leaked not in cef

    js = format_json_event(event).decode("utf-8")
    assert '"severity":"high"' in js
    for leaked in ("user:secret", "tool_input", "IGNORE PREVIOUS"):
        assert leaked not in js


def test_severity_kind_and_enabled_routing() -> None:
    high_only = SiemRoute(endpoint_url="https://siem.example.test/cef", min_severity="high")
    assert should_export(_event(severity="critical"), high_only) is True
    assert should_export(_event(severity="high"), high_only) is True
    assert should_export(_event(severity="medium"), high_only) is False
    assert should_export(_event(severity="low"), high_only) is False

    incidents_only = SiemRoute(
        endpoint_url="https://siem.example.test/cef", kinds=frozenset({"incident"})
    )
    assert should_export(_event(kind="finding"), incidents_only) is False
    assert should_export(_event(kind="incident", severity="critical"), incidents_only) is True

    disabled = SiemRoute(endpoint_url="https://siem.example.test/cef", enabled=False)
    assert should_export(_event(), disabled) is False


def test_http_sink_sends_signed_cef_with_bearer_token() -> None:
    transport, connection = _transport(status=200)
    sink = HttpSiemSink(transport)
    route = SiemRoute(
        endpoint_url="https://siem.example.test/cef",
        sign_secret="whsec_x",
        auth_token="tok",
        min_severity="high",
    )

    response = sink.export(_event(), route, now=1700000000)

    assert response is not None and response.ok
    method, target, body, headers = connection.request_args
    assert method == "POST"
    assert target == "/cef"
    assert body.startswith(b"CEF:0|")
    assert headers["Authorization"] == "Bearer tok"
    assert headers["X-Tracewarden-Event-Id"] == "e1"
    signature = headers["X-Tracewarden-Signature"]
    assert verify_webhook_signature("whsec_x", signature, body, now=1700000000) is True


def test_sink_skips_filtered_event_without_transport() -> None:
    def factory(*_args):
        raise AssertionError("transport must not be called for filtered events")

    transport = HTTPWebhookTransport(resolver=_public_resolver, connection_factory=factory)
    result = HttpSiemSink(transport).export(
        _event(severity="low"),
        SiemRoute(endpoint_url="https://siem.example.test/cef", min_severity="high"),
    )
    assert result is None


def test_egress_rejection_and_non_https_never_connect() -> None:
    def factory(*_args):
        raise AssertionError("connection factory must not run for rejected destinations")

    private_transport = HTTPWebhookTransport(resolver=_private_resolver, connection_factory=factory)
    response = HttpSiemSink(private_transport).export(
        _event(), SiemRoute(endpoint_url="https://siem.example.test/cef", sign_secret="s")
    )
    assert response is not None and response.ok is False and response.status_code == 0

    http_transport = HTTPWebhookTransport(resolver=_public_resolver, connection_factory=factory)
    http_response = HttpSiemSink(http_transport).export(
        _event(), SiemRoute(endpoint_url="http://siem.example.test/cef")
    )
    assert http_response.ok is False and http_response.status_code == 0


def test_soar_action_allow_deny_and_disabled_route() -> None:
    transport, connection = _transport(status=200)
    client = HttpSoarClient(transport)
    route = SoarRoute(
        orchestrator_url="https://xsoar.example.test/invoke",
        sign_secret="whsec_x",
        allowed_actions=frozenset({"block_tool"}),
    )

    ok = client.invoke(
        SoarAction(action="block_tool", event_id="e1", parameters={"tool": "shell"}),
        _event(),
        route,
        now=1700000000,
    )
    assert ok.ok
    _, target, body, headers = connection.request_args
    assert target == "/invoke"
    assert b'"action":"block_tool"' in body
    assert b'"event_id":"e1"' in body
    assert verify_webhook_signature("whsec_x", headers["X-Tracewarden-Signature"], body, now=1700000000)

    denied = client.invoke(SoarAction(action="isolate_host", event_id="e1"), _event(), route)
    assert denied.status_code == 403

    disabled = client.invoke(
        SoarAction(action="block_tool", event_id="e1"),
        _event(),
        SoarRoute(orchestrator_url="https://xsoar.example.test", enabled=False),
    )
    assert disabled.status_code == 403
