"""Shared destination checks for stored webhook endpoints and delivery workers."""

from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlsplit


def validate_webhook_destination(value: str) -> str:
    """Accept only HTTPS destinations that are not obviously local or private.

    DNS answers are checked again by the delivery transport and pinned to the
    validated address for the connection. This function alone is not an SSRF
    boundary; callers that make network requests must use the guarded transport.
    """
    parsed = urlsplit(value)
    hostname = parsed.hostname
    if parsed.scheme.casefold() != "https" or not hostname:
        raise ValueError("Webhook destinations must use HTTPS and include a hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Webhook destinations cannot include URL credentials.")
    if parsed.fragment:
        raise ValueError("Webhook destinations cannot include a URL fragment.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Webhook destinations cannot contain control characters.")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("Webhook destination has an invalid port.") from exc

    host = hostname.rstrip(".").casefold()
    try:
        address = ip_address(host)
    except ValueError:
        if (
            "." not in host
            or host == "localhost"
            or host.endswith((".localhost", ".local", ".internal"))
            or all(character in "0123456789." for character in host)
        ):
            raise ValueError("Webhook destinations must use a public DNS hostname.")
    else:
        if not address.is_global:
            raise ValueError("Webhook destinations cannot use non-public IP addresses.")
    return value
