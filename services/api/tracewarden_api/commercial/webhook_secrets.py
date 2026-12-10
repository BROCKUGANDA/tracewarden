"""Authenticated encryption for webhook signing secrets persisted for workers."""

from __future__ import annotations

import base64
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class WebhookSecretCipher:
    """AES-256-GCM envelope using a deployment-managed master secret."""

    def __init__(self, master_secret: str) -> None:
        if len(master_secret.encode("utf-8")) < 32:
            raise ValueError("Webhook secret encryption key must contain at least 32 bytes.")
        self._key = hashlib.sha256(
            b"TRACEWARDEN/webhook-secret/v1\0" + master_secret.encode("utf-8")
        ).digest()
        self._cipher = AESGCM(self._key)

    @staticmethod
    def _aad(tenant_id: str, endpoint_id: str) -> bytes:
        return f"tracewarden:webhook-secret:v1:{tenant_id}:{endpoint_id}".encode("utf-8")

    def encrypt(self, secret: str, *, tenant_id: str, endpoint_id: str) -> str:
        nonce = os.urandom(12)
        ciphertext = self._cipher.encrypt(
            nonce,
            secret.encode("utf-8"),
            self._aad(tenant_id, endpoint_id),
        )
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, token: str, *, tenant_id: str, endpoint_id: str) -> str:
        try:
            packed = base64.urlsafe_b64decode(token.encode("ascii"))
            if len(packed) < 12 + 16:
                raise ValueError("Encrypted webhook secret is truncated.")
            plaintext = self._cipher.decrypt(
                packed[:12],
                packed[12:],
                self._aad(tenant_id, endpoint_id),
            )
            return plaintext.decode("utf-8")
        except (InvalidTag, UnicodeDecodeError, ValueError) as exc:
            raise ValueError("Stored webhook secret could not be authenticated.") from exc
