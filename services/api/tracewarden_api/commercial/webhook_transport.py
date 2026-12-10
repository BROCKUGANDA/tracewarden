"""Direct HTTPS delivery with public-address validation and DNS pinning."""

from __future__ import annotations

import http.client
import socket
import ssl
from collections.abc import Callable
from ipaddress import ip_address
from urllib.parse import urlsplit, urlunsplit

from tracewarden_api.commercial.webhook_security import validate_webhook_destination
from tracewarden_api.commercial.webhooks import DeliveryRequest, DeliveryResponse

MAX_WEBHOOK_REQUEST_BYTES = 256 * 1024
MAX_WEBHOOK_RESPONSE_BYTES = 4096
MAX_TRANSPORT_TIMEOUT_SECONDS = 30.0


class WebhookDestinationRejected(ValueError):
    """The URL resolved to a non-public or malformed network destination."""


def resolve_public_addresses(host: str, port: int) -> list[str]:
    """Resolve a host and reject the entire answer set if any address is unsafe."""
    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise WebhookDestinationRejected("destination DNS lookup failed") from exc

    addresses: list[str] = []
    for answer in answers:
        raw_address = answer[4][0].split("%", 1)[0]
        try:
            address = ip_address(raw_address)
        except ValueError as exc:
            raise WebhookDestinationRejected("destination DNS answer was invalid") from exc
        if not address.is_global:
            raise WebhookDestinationRejected("destination DNS answer was not public")
        normalized = str(address)
        if normalized not in addresses:
            addresses.append(normalized)
    if not addresses:
        raise WebhookDestinationRejected("destination DNS lookup returned no addresses")
    return addresses


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection that connects to a previously validated numeric address."""

    def __init__(self, host: str, port: int, address: str, timeout: float) -> None:
        self._pinned_address = address
        context = ssl.create_default_context()
        super().__init__(host, port, timeout=timeout, context=context)

    def connect(self) -> None:
        if self._tunnel_host:
            raise WebhookDestinationRejected("HTTP tunnels are not supported")
        raw_socket = socket.create_connection(
            (self._pinned_address, self.port), timeout=self.timeout
        )
        self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)


ConnectionFactory = Callable[[str, int, str, float], http.client.HTTPSConnection]
AddressResolver = Callable[[str, int], list[str]]


def _open_pinned_connection(
    host: str, port: int, address: str, timeout: float
) -> http.client.HTTPSConnection:
    return _PinnedHTTPSConnection(host, port, address, timeout)


class HTTPWebhookTransport:
    """Sends one signed webhook over direct, pinned HTTPS.

    The implementation does not read proxy environment variables, does not
    follow redirects, verifies TLS certificates and hostnames, and connects to
    one of the public IPs validated immediately before the request.
    """

    def __init__(
        self,
        *,
        resolver: AddressResolver = resolve_public_addresses,
        connection_factory: ConnectionFactory = _open_pinned_connection,
    ) -> None:
        self._resolver = resolver
        self._connection_factory = connection_factory

    def send(
        self, request: DeliveryRequest, *, timeout: float = 10.0
    ) -> DeliveryResponse:
        if len(request.body) > MAX_WEBHOOK_REQUEST_BYTES:
            return DeliveryResponse(status_code=413, body="request payload exceeds limit")
        try:
            validate_webhook_destination(request.url)
            parsed = urlsplit(request.url)
            host = parsed.hostname.rstrip(".").encode("idna").decode("ascii").lower()
            port = parsed.port or 443
            addresses = self._resolver(host, port)
            if not addresses:
                raise WebhookDestinationRejected("destination DNS lookup returned no addresses")
            checked: list[str] = []
            for candidate in addresses:
                address = ip_address(candidate.split("%", 1)[0])
                if not address.is_global:
                    raise WebhookDestinationRejected("destination DNS answer was not public")
                checked.append(str(address))
        except (ValueError, OSError) as exc:
            message = (
                str(exc)
                if isinstance(exc, WebhookDestinationRejected)
                else "destination rejected by egress policy"
            )
            return DeliveryResponse(status_code=0, body=message[:160])

        timeout = min(max(float(timeout), 0.1), MAX_TRANSPORT_TIMEOUT_SECONDS)
        connection = None
        try:
            connection = self._connection_factory(host, port, checked[0], timeout)
            target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
            authority_host = f"[{host}]" if ":" in host else host
            authority = authority_host if port == 443 else f"{authority_host}:{port}"
            headers = {
                key: value
                for key, value in request.headers.items()
                if key.casefold()
                not in {"host", "content-length", "transfer-encoding", "connection"}
            }
            headers["Host"] = authority
            headers["Content-Length"] = str(len(request.body))
            headers["Connection"] = "close"
            connection.request("POST", target, body=request.body, headers=headers)
            response = connection.getresponse()
            # Bound response reads; status is enough for delivery and we never
            # persist remote response bodies or follow a 3xx Location.
            response.read(MAX_WEBHOOK_RESPONSE_BYTES)
            return DeliveryResponse(status_code=response.status, body=f"HTTP {response.status}")
        except Exception:
            return DeliveryResponse(status_code=0, body="HTTPS delivery failed")
        finally:
            if connection is not None:
                connection.close()
