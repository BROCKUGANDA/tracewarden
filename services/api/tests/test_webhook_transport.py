"""SSRF-safe webhook transport contracts with deterministic network fakes."""

from __future__ import annotations

import socket

import pytest

from tracewarden_api.commercial import webhook_transport
from tracewarden_api.commercial.webhook_transport import HTTPWebhookTransport
from tracewarden_api.commercial.webhooks import DeliveryRequest


class _Response:
    def __init__(self, status: int) -> None:
        self.status = status
        self.read_sizes: list[int] = []

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        return b"response body must not be retained"


class _Connection:
    def __init__(self, status: int) -> None:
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


def _request(url: str = "https://hooks.example.test/events?channel=security") -> DeliveryRequest:
    return DeliveryRequest(
        url=url,
        headers={"Content-Type": "application/json", "X-Tracewarden-Signature": "t=1,v1=abc"},
        body=b'{"event":"analysis.completed"}',
    )


def test_transport_pins_public_address_and_does_not_follow_redirects() -> None:
    connection = _Connection(status=302)
    captured: dict[str, object] = {}

    def resolver(host: str, port: int) -> list[str]:
        captured["resolved"] = (host, port)
        return ["93.184.216.34"]

    def connection_factory(host: str, port: int, address: str, timeout: float) -> _Connection:
        captured["connected"] = (host, port, address, timeout)
        return connection

    response = HTTPWebhookTransport(
        resolver=resolver,
        connection_factory=connection_factory,
    ).send(_request(), timeout=90)

    assert response.status_code == 302
    assert response.body == "HTTP 302"
    assert captured["resolved"] == ("hooks.example.test", 443)
    assert captured["connected"] == ("hooks.example.test", 443, "93.184.216.34", 30.0)
    assert connection.request_args is not None
    method, target, body, headers = connection.request_args
    assert method == "POST"
    assert target == "/events?channel=security"
    assert body == _request().body
    assert headers["Host"] == "hooks.example.test"
    assert headers["Connection"] == "close"
    assert headers["Content-Length"] == str(len(body))
    assert connection.response.read_sizes == [4096]
    assert connection.closed


def test_transport_rejects_mixed_public_and_private_dns_answers() -> None:
    connected = False

    def connection_factory(*_args) -> _Connection:
        nonlocal connected
        connected = True
        return _Connection(status=204)

    response = HTTPWebhookTransport(
        resolver=lambda _host, _port: ["93.184.216.34", "10.20.0.8"],
        connection_factory=connection_factory,
    ).send(_request())

    assert response.status_code == 0
    assert "not public" in response.body
    assert not connected


def test_transport_does_not_resolve_oversized_payloads() -> None:
    resolved = False

    def resolver(_host: str, _port: int) -> list[str]:
        nonlocal resolved
        resolved = True
        return ["93.184.216.34"]

    request = DeliveryRequest(url=_request().url, headers={}, body=b"x" * (256 * 1024 + 1))
    response = HTTPWebhookTransport(resolver=resolver).send(request)

    assert response.status_code == 413
    assert not resolved


def test_pinned_https_connection_uses_numeric_address_and_original_tls_name(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _TlsContext:
        def wrap_socket(self, raw_socket, *, server_hostname: str):
            captured["server_hostname"] = server_hostname
            return ("tls", raw_socket)

    def connect(address, *, timeout):
        captured["socket_address"] = address
        captured["timeout"] = timeout
        return "tcp-socket"

    monkeypatch.setattr(webhook_transport.socket, "create_connection", connect)
    connection = webhook_transport._PinnedHTTPSConnection(
        "hooks.example.test", 443, "93.184.216.34", timeout=7.5
    )
    connection._context = _TlsContext()
    connection.connect()

    assert captured == {
        "socket_address": ("93.184.216.34", 443),
        "timeout": 7.5,
        "server_hostname": "hooks.example.test",
    }
    assert connection.sock == ("tls", "tcp-socket")


def test_dns_resolver_checks_every_answer(monkeypatch) -> None:
    answers = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700:4700::1111", 443, 0, 0)),
    ]
    monkeypatch.setattr(webhook_transport.socket, "getaddrinfo", lambda *_a, **_k: answers)
    assert webhook_transport.resolve_public_addresses("hooks.example.test", 443) == [
        "93.184.216.34",
        "2606:4700:4700::1111",
    ]

    answers.append((socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.4", 443)))
    with pytest.raises(webhook_transport.WebhookDestinationRejected):
        webhook_transport.resolve_public_addresses("hooks.example.test", 443)
