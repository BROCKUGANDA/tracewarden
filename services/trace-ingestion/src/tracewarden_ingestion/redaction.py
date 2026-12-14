"""Sensitive-field detection and redaction.

Two layers:

1. **Structural**: field *names* that are conventionally sensitive
   (``password``, ``api_key``, ``authorization`` ...) are redacted regardless
   of value, so a weak secret in a strong-named field is still removed.
2. **Value patterns**: private-key blocks, provider API keys, bearer tokens,
   JWTs, ``KEY=value`` credential pairs, emails, internal URLs and
   high-entropy tokens (Shannon entropy heuristic).

Redaction happens before anything leaves the process. The audit trail records
*where* something was redacted (JSON pointer, category, detector) and never
the value itself.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .jsonio import build_pointer, escape_pointer_token

REDACTED = "[REDACTED]"


def sha256_short(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]


# --- structural field names -------------------------------------------------

SENSITIVE_KEY_PARTS = frozenset({
    "password", "passwd", "secret", "token", "api_key", "apikey", "api-key",
    "authorization", "auth", "credential", "credentials", "private_key",
    "access_key", "session_key", "cookie", "set-cookie", "client_secret",
    "refresh_token", "id_token", "bearer", "x-api-key",
})

SENSITIVE_KEY_SUFFIXES = ("_secret", "_token", "_password", "_key", "_credential", "_credentials")

# Keys that merely *contain* a sensitive word but are safe metadata.
NON_SECRET_KEYS = frozenset({
    "token_count", "tokens", "token_usage", "max_tokens", "prompt_tokens",
    "completion_tokens", "total_tokens", "secret_scanning", "authorized",
    "authorization_status", "auth_method", "auth_type", "key_id", "key_name",
    "token_type",
})


def is_sensitive_key(key: str) -> bool:
    lowered = key.lower().strip()
    if lowered in NON_SECRET_KEYS:
        return False
    if lowered in SENSITIVE_KEY_PARTS:
        return True
    if any(lowered.endswith(suffix) for suffix in SENSITIVE_KEY_SUFFIXES):
        return True
    parts = re.split(r"[^a-z0-9]+", lowered)
    return any(part in SENSITIVE_KEY_PARTS for part in parts if part)


# --- value detectors --------------------------------------------------------

@dataclass(frozen=True)
class Detector:
    category: str
    pattern: re.Pattern[str]
    description: str


_PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z0-9]+ )?PRIVATE KEY-----",
    re.DOTALL,
)

DETECTORS: tuple[Detector, ...] = (
    Detector("private_keys", _PRIVATE_KEY, "PEM private key block"),
    Detector(
        "api_keys",
        re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
        "provider API key (OpenAI/AWS/GitHub/Slack style)",
    ),
    Detector(
        "credentials",
        re.compile(
            r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret)"
            r"\s*[:=]\s*[\"']?([^\s\"',;]{6,})"
        ),
        "KEY=value credential pair",
    ),
    Detector(
        "bearer_tokens",
        re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{10,}=*"),
        "Authorization: Bearer token",
    ),
    Detector(
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "JSON Web Token",
    ),
    Detector(
        "emails",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "email address",
    ),
)

def _looks_like_word(token: str) -> bool:
    """Natural-language-ish tokens (mostly lowercase letters) are not secrets."""
    letters = sum(1 for c in token if c.isalpha())
    if letters / len(token) < 0.6:
        return False
    has_digit = any(c.isdigit() for c in token)
    has_upper = any(c.isupper() for c in token)
    if not (has_digit or has_upper):
        return True  # all-lowercase word(s)
    # Path/identifier-like tokens such as "langchain_core/runnable/uuid-1234":
    # lowercase segments joined by separators, mostly letters.
    if (
        re.fullmatch(r"[a-z0-9_.:/-]+", token)
        and any(sep in token for sep in "-_/.")
        and not has_upper
    ):
        return True
    # CamelCase identifiers like "parentEventId" are words, not secrets.
    return bool(re.fullmatch(r"[A-Za-z]+", token))
_ENTROPY_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{16,}")


def shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts: dict[str, int] = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    total = len(text)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())



@dataclass
class RedactionConfig:
    enabled: bool = True
    categories: frozenset[str] = frozenset({
        "private_keys", "credentials", "api_keys", "bearer_tokens", "jwt",
        "emails", "internal_urls", "high_entropy",
    })
    min_entropy: float = 4.0
    min_length: int = 20
    internal_suffixes: tuple[str, ...] = (".internal", ".local", ".corp", ".lan", ".cluster.local", ".svc")
    internal_cidr_prefixes: tuple[str, ...] = ("10.", "192.168.", "172.16.", "127.", "169.254.")
    placeholder: str = REDACTED


@dataclass
class RedactionRecord:
    """One audit entry: what category was removed and where. Never the value."""

    pointer: str
    category: str
    detector: str

    def as_dict(self) -> dict[str, str]:
        return {"pointer": self.pointer, "category": self.category, "detector": self.detector}


@dataclass
class RedactionResult:
    value: Any
    records: list[RedactionRecord] = field(default_factory=list)

    @property
    def redacted(self) -> bool:
        return bool(self.records)

    def summary(self) -> dict[str, Any]:
        by_category: dict[str, int] = {}
        for record in self.records:
            by_category[record.category] = by_category.get(record.category, 0) + 1
        return {
            "redacted": self.redacted,
            "count": len(self.records),
            "by_category": by_category,
            "fields": [r.as_dict() for r in self.records],
        }


_HOST_URL = re.compile(r"(?i)\b(?:https?|ftp|grpc|ws|wss|postgres(?:ql)?|mysql|redis|mongodb(?:\+srv)?|amqp)://([^/\s\"'<>]+)")

_URL_USERINFO = re.compile(
    r"(?i)\b(?:https?|ftp|grpc|ws|wss|postgres(?:ql)?|mysql|redis|mongodb(?:\+srv)?|amqp)://"
    r"[^/\s\"'<>@]+@"
)


class Redactor:
    def __init__(self, config: RedactionConfig | None = None):
        self.config = config or RedactionConfig()

    @classmethod
    def from_settings(cls, settings: Any) -> Redactor:
        return cls(RedactionConfig(
            enabled=settings.redaction_enabled,
            categories=settings.redaction_category_set,
            min_entropy=settings.redaction_min_entropy,
            min_length=settings.redaction_min_length,
            internal_suffixes=settings.internal_suffixes,
            internal_cidr_prefixes=settings.internal_cidr_prefixes,
        ))

    # --- public API -----------------------------------------------------
    def redact_text(self, text: str, pointer: str = "") -> RedactionResult:
        if not self.config.enabled or not text:
            return RedactionResult(text)
        records: list[RedactionRecord] = []
        out = text

        if "credentials" in self.config.categories:
            out, records_userinfo = self._redact_url_userinfo(out, pointer)
            records.extend(records_userinfo)

        for detector in DETECTORS:
            if detector.category not in self.config.categories:
                continue
            out, hits = self._apply_regex(out, detector)
            records.extend(RedactionRecord(pointer, detector.category, hits[0]) for _ in range(hits[1]))

        if "internal_urls" in self.config.categories:
            out, records_internal = self._redact_internal_urls(out, pointer)
            records.extend(records_internal)

        if "high_entropy" in self.config.categories:
            out, records_entropy = self._redact_high_entropy(out, pointer)
            records.extend(records_entropy)

        return RedactionResult(out, records)

    def redact_value(self, value: Any, pointer: str = "") -> RedactionResult:
        """Recursively redact a JSON-like value."""
        if not self.config.enabled:
            return RedactionResult(value)
        records: list[RedactionRecord] = []

        def walk(node: Any, ptr: str) -> Any:
            if isinstance(node, dict):
                out: dict[str, Any] = {}
                for key, child in node.items():
                    child_ptr = f"{ptr}/{escape_pointer_token(str(key))}"
                    if is_sensitive_key(str(key)) and child not in (None, "", [], {}):
                        out[key] = self.config.placeholder
                        records.append(RedactionRecord(
                            child_ptr, "credentials", "sensitive-field-name"
                        ))
                    else:
                        out[key] = walk(child, child_ptr)
                return out
            if isinstance(node, list):
                return [walk(child, f"{ptr}/{i}") for i, child in enumerate(node)]
            if isinstance(node, str):
                result = self.redact_text(node, ptr)
                records.extend(result.records)
                return result.value
            return node

        return RedactionResult(walk(value, pointer), records)

    # --- internals ------------------------------------------------------
    def _apply_regex(self, text: str, detector: Detector) -> tuple[str, tuple[str, int]]:
        count = 0

        def repl(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            if detector.category == "credentials" and match.group(1):
                # Keep the key name, redact the value.
                whole = match.group(0)
                value = match.group(1)
                return whole[: whole.rfind(value)] + self.config.placeholder
            return self.config.placeholder

        new = detector.pattern.sub(repl, text)
        return new, (detector.description, count)

    def _redact_url_userinfo(
        self, text: str, pointer: str
    ) -> tuple[str, list[RedactionRecord]]:
        records: list[RedactionRecord] = []

        def repl(match: re.Match[str]) -> str:
            records.append(RedactionRecord(pointer, "credentials", "url-userinfo"))
            scheme = match.group(0).split("://", 1)[0]
            return f"{scheme}://"

        return _URL_USERINFO.sub(repl, text), records

    def _redact_internal_urls(
        self, text: str, pointer: str
    ) -> tuple[str, list[RedactionRecord]]:
        records: list[RedactionRecord] = []

        def repl(match: re.Match[str]) -> str:
            host_port = match.group(1)
            host = host_port.split(":", 1)[0].lower()
            internal = host.endswith(self.config.internal_suffixes) or host in {
                "localhost", "metadata", "metadata.google.internal",
            } or any(host.startswith(prefix) for prefix in self.config.internal_cidr_prefixes) or (
                host == "127.0.0.1"
            )
            if not internal:
                return match.group(0)
            records.append(RedactionRecord(pointer, "internal_urls", "internal-hostname"))
            scheme = match.group(0).split("://", 1)[0]
            return f"{scheme}://{self.config.placeholder}"

        return _HOST_URL.sub(repl, text), records

    def _redact_high_entropy(self, text: str, pointer: str) -> tuple[str, list[RedactionRecord]]:
        records: list[RedactionRecord] = []

        def repl(match: re.Match[str]) -> str:
            token = match.group(0)
            if len(token) < self.config.min_length:
                return token
            if _looks_like_word(token):
                return token
            if shannon_entropy(token) < self.config.min_entropy:
                return token
            records.append(RedactionRecord(pointer, "high_entropy", "entropy-heuristic"))
            return self.config.placeholder

        return _ENTROPY_TOKEN.sub(repl, text), records


def redact_texts(
    texts: Iterable[tuple[str, str]],
    redactor: Redactor,
    base_pointer: str,
) -> tuple[dict[str, str], list[RedactionRecord]]:
    """Redact (field, value) pairs, returning field -> redacted text and records."""
    out: dict[str, str] = {}
    records: list[RedactionRecord] = []
    for name, text in texts:
        result = redactor.redact_text(text, build_pointer(base_pointer, name))
        out[name] = result.value
        records.extend(result.records)
    return out, records
