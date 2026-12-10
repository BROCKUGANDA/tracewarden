"""OIDC SSO seam: discovery, code exchange, and id_token verification.

Active only when issuer/client credentials are configured (validated as a
set in Settings). Endpoints refuse with 503 ``oidc-not-configured`` when
unset. A successful callback returns the verified identity and the user's
tenant memberships; it deliberately mints no API credential and sets no
session — the web tier owns session establishment (see the web credential
boundary), so a stolen callback response is not a bearer credential.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWKClient

from tracewarden_api.config import Settings
from tracewarden_api.problems import ProblemError

_MAX_DISCOVERY_BYTES = 64 * 1024
_ALGORITHMS = ["RS256", "ES256", "RS384", "ES384", "RS512", "ES512"]


def oidc_configured(settings: Settings) -> bool:
    return bool(
        settings.oidc_issuer_url and settings.oidc_client_id and settings.oidc_client_secret
    )


def _require_configured(settings: Settings) -> None:
    if not oidc_configured(settings):
        raise ProblemError(
            503, "oidc-not-configured", "Service Unavailable",
            detail="OIDC SSO is not configured on this deployment.",
        )


def _bounded_json(
    response: httpx.Response, *, code: str, detail: str
) -> dict[str, Any]:
    body = response.content
    if len(body) > _MAX_DISCOVERY_BYTES:
        raise ProblemError(502, code, "Bad Gateway", detail=detail)
    try:
        document = json.loads(body)
    except ValueError as exc:
        raise ProblemError(502, code, "Bad Gateway", detail=detail) from exc
    if not isinstance(document, dict):
        raise ProblemError(502, code, "Bad Gateway", detail=detail)
    return document


def fetch_discovery(
    settings: Settings, *, transport: httpx.BaseTransport | None = None
) -> dict[str, Any]:
    _require_configured(settings)
    url = settings.oidc_issuer_url.rstrip("/") + "/.well-known/openid-configuration"
    try:
        with httpx.Client(
            timeout=10.0, follow_redirects=False, trust_env=False, transport=transport
        ) as client:
            response = client.get(url, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise ProblemError(
            502, "oidc-discovery-failed", "Bad Gateway",
            detail="The OIDC issuer discovery document could not be fetched.",
        ) from exc
    if response.status_code >= 400:
        raise ProblemError(
            502, "oidc-discovery-failed", "Bad Gateway",
            detail="The OIDC issuer discovery document could not be fetched.",
        )
    document = _bounded_json(
        response,
        code="oidc-discovery-failed",
        detail="The OIDC issuer returned an invalid discovery document.",
    )
    issuer = str(document.get("issuer") or "").rstrip("/")
    if issuer != settings.oidc_issuer_url.rstrip("/"):
        raise ProblemError(
            502, "oidc-discovery-failed", "Bad Gateway",
            detail="The OIDC discovery document issuer does not match the configured issuer.",
        )
    for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not isinstance(document.get(field), str) or not document[field]:
            raise ProblemError(
                502, "oidc-discovery-failed", "Bad Gateway",
                detail=f"The OIDC discovery document is missing {field}.",
            )
    return document


def build_authorize_url(
    settings: Settings,
    discovery: dict[str, Any],
    *,
    redirect_uri: str,
    state: str,
    code_challenge: str | None = None,
) -> str:
    _require_configured(settings)
    params = {
        "client_id": settings.oidc_client_id,
        "response_type": "code",
        "scope": "openid email profile",
        "redirect_uri": redirect_uri,
        "state": state,
    }
    if code_challenge:
        params["code_challenge"] = code_challenge
        params["code_challenge_method"] = "S256"
    return f"{discovery['authorization_endpoint']}?{urlencode(params)}"


def exchange_code(
    settings: Settings,
    discovery: dict[str, Any],
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    _require_configured(settings)
    try:
        with httpx.Client(
            timeout=10.0, follow_redirects=False, trust_env=False, transport=transport
        ) as client:
            response = client.post(
                discovery["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": settings.oidc_client_id,
                    "client_secret": settings.oidc_client_secret,
                    **({"code_verifier": code_verifier} if code_verifier else {}),
                },
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise ProblemError(
            502, "oidc-token-failed", "Bad Gateway",
            detail="The authorization code exchange failed.",
        ) from exc
    if response.status_code >= 400:
        raise ProblemError(
            502, "oidc-token-failed", "Bad Gateway",
            detail="The authorization code exchange failed.",
        )
    document = _bounded_json(
        response,
        code="oidc-token-failed",
        detail="The token endpoint returned an invalid response.",
    )
    id_token = document.get("id_token")
    if not isinstance(id_token, str) or not id_token:
        raise ProblemError(
            502, "oidc-token-failed", "Bad Gateway",
            detail="The token endpoint did not return an id_token.",
        )
    return id_token


def _signing_key(discovery: dict[str, Any], token: str) -> Any:
    client = PyJWKClient(discovery["jwks_uri"])
    return client.get_signing_key_from_jwt(token).key


def verify_id_token(
    settings: Settings, discovery: dict[str, Any], token: str
) -> dict[str, Any]:
    _require_configured(settings)
    try:
        key = _signing_key(discovery, token)
        claims = jwt.decode(
            token,
            key,
            algorithms=_ALGORITHMS,
            audience=settings.oidc_client_id,
            issuer=settings.oidc_issuer_url.rstrip("/"),
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise ProblemError(
            401, "oidc-invalid-token", "Unauthorized",
            detail="The identity token could not be verified.",
        ) from exc
    if not isinstance(claims, dict):
        raise ProblemError(
            401, "oidc-invalid-token", "Unauthorized",
            detail="The identity token could not be verified.",
        )
    return claims
