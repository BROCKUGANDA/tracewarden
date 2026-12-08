"""Hardened JSON reading and RFC 6901 JSON pointer helpers.

Untrusted payloads are parsed once, with limits that bound the work a hostile
document can cause: maximum nesting depth, maximum string length, no duplicate
object keys and no non-finite numbers. Each violation maps to a stable
ingestion failure code (see :mod:`tracewarden_ingestion.codes`).
"""

from __future__ import annotations

import json
from typing import Any

from .codes import IngestionErrorCode, IngestionFailure


class HardenedJSONError(ValueError):
    """Raised by :func:`loads_hardened` with a cataloged code."""

    def __init__(self, code: IngestionErrorCode, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def _reject_constant(name: str) -> Any:
    raise HardenedJSONError(
        IngestionErrorCode.NON_FINITE_NUMBER, f"non-finite number {name} is not valid JSON"
    )


def _pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise HardenedJSONError(
                IngestionErrorCode.DUPLICATE_JSON_KEY, f"duplicate object key {key!r}"
            )
        obj[key] = value
    return obj


def check_limits(
    value: Any,
    *,
    max_depth: int,
    max_string_length: int,
    pointer: str = "",
) -> None:
    """Validate depth and string length of an already-parsed JSON value."""
    stack: list[tuple[Any, int, str]] = [(value, 0, pointer)]
    while stack:
        node, depth, ptr = stack.pop()
        if depth > max_depth:
            raise HardenedJSONError(
                IngestionErrorCode.PARSE_DEPTH_EXCEEDED,
                f"JSON nesting deeper than {max_depth} at {ptr or '/'}",
            )
        if isinstance(node, str):
            if len(node) > max_string_length:
                raise HardenedJSONError(
                    IngestionErrorCode.STRING_TOO_LONG,
                    f"string of {len(node)} characters at {ptr or '/'} exceeds {max_string_length}",
                )
        elif isinstance(node, dict):
            for key, child in node.items():
                if len(key) > max_string_length:
                    raise HardenedJSONError(
                        IngestionErrorCode.STRING_TOO_LONG,
                        f"object key at {ptr or '/'} exceeds {max_string_length} characters",
                    )
                stack.append((child, depth + 1, f"{ptr}/{escape_pointer_token(key)}"))
        elif isinstance(node, list):
            for index, child in enumerate(node):
                stack.append((child, depth + 1, f"{ptr}/{index}"))


def loads_hardened(
    data: bytes | str,
    *,
    max_depth: int = 64,
    max_string_length: int = 1_000_000,
) -> Any:
    """Parse JSON with hardening limits, raising :class:`HardenedJSONError`."""
    try:
        value = json.loads(
            data,
            parse_constant=_reject_constant,
            object_pairs_hook=_pairs_hook,
        )
    except HardenedJSONError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
        if isinstance(exc, RecursionError):
            raise HardenedJSONError(
                IngestionErrorCode.PARSE_DEPTH_EXCEEDED, "JSON nesting exceeds parser limits"
            ) from exc
        raise HardenedJSONError(IngestionErrorCode.INVALID_JSON, f"invalid JSON: {exc}") from exc
    check_limits(value, max_depth=max_depth, max_string_length=max_string_length)
    return value


def to_failure(exc: HardenedJSONError) -> IngestionFailure:
    return IngestionFailure(exc.code, exc.message)


# --- JSON pointer helpers -------------------------------------------------


def escape_pointer_token(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def unescape_pointer_token(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def parse_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"invalid JSON pointer {pointer!r}")
    return [unescape_pointer_token(t) for t in pointer[1:].split("/")]


def build_pointer(*tokens: str | int) -> str:
    return "".join(f"/{escape_pointer_token(str(t))}" for t in tokens)


def resolve_pointer(document: Any, pointer: str) -> Any:
    node = document
    for token in parse_pointer(pointer):
        if isinstance(node, list):
            node = node[int(token)]
        elif isinstance(node, dict):
            node = node[token]
        else:
            raise KeyError(f"cannot descend into {type(node).__name__} at {token!r}")
    return node


def get_path(document: Any, *path: str | int, default: Any = None) -> Any:
    node = document
    for key in path:
        if isinstance(node, dict) and isinstance(key, str) and key in node:
            node = node[key]
        elif isinstance(node, list) and isinstance(key, int) and -len(node) <= key < len(node):
            node = node[key]
        else:
            return default
    return node
