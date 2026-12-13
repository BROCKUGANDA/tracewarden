"""Artifact storage backends.

``StorageBackend`` is the seam; ``LocalFilesystemStorage`` is the
deterministic implementation (tenant-scoped paths, content-addressed by
sha256) and ``MemoryStorage`` backs tests. S3 is a documented seam: implement
``StorageBackend`` against boto3 / an S3-compatible endpoint (MinIO in the
platform architecture) with the same key layout - see README "Storage".
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .codes import IngestionErrorCode, IngestionFailure

_UNSAFE = set('/\\:*?"<>|')


def safe_segment(value: str) -> str:
    """Make a path segment safe: no separators, no traversal, no wildcards."""
    cleaned = "".join("_" if (c in _UNSAFE or ord(c) < 32) else c for c in value)
    cleaned = cleaned.strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        cleaned = "_"
    return cleaned[:128]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class StoredArtifact:
    key: str
    sha256: str
    size: int

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "sha256": self.sha256, "size": self.size}


@runtime_checkable
class StorageBackend(Protocol):
    def put(self, key: str, data: bytes) -> StoredArtifact: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> bool: ...

    def list(self, prefix: str = "") -> list[str]: ...


class LocalFilesystemStorage:
    """Tenant-scoped, content-addressed artifacts under ``root``.

    Key layout: ``<root>/<tenant>/<trace_id>/<name>``. Writes are atomic
    (temporary file + ``os.replace``) so an interrupted write never leaves a
    partial artifact behind under the final key.
    """

    name = "local"

    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        parts = [p for p in key.split("/") if p not in ("", ".")]
        if any(p == ".." for p in parts):
            raise IngestionFailure(
                IngestionErrorCode.MALFORMED_EVENT, f"unsafe storage key {key!r}"
            )
        parts = [safe_segment(p) for p in parts]
        if not parts:
            raise IngestionFailure(IngestionErrorCode.MALFORMED_EVENT, "empty storage key")
        return self.root.joinpath(*parts)

    @staticmethod
    def _writer_identity() -> str:
        return f"{os.getpid()}-{threading.get_ident()}"

    @staticmethod
    def _matches_existing(path: Path, size: int, digest: str) -> bool:
        try:
            if path.stat().st_size != size:
                return False
            existing_digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(64 * 1024), b""):
                    existing_digest.update(chunk)
            return existing_digest.hexdigest() == digest
        except OSError:
            return False

    def put(self, key: str, data: bytes) -> StoredArtifact:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(
            f".{path.name}.tmp-{self._writer_identity()}-{uuid.uuid4().hex}"
        )
        digest = sha256_hex(data)
        try:
            with open(tmp, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.replace(tmp, path)
            except PermissionError:
                # Windows and some shared filesystems can reject concurrent
                # renames to one content-addressed destination. Treat a
                # byte-identical winner as the successful idempotent write.
                if not self._matches_existing(path, len(data), digest):
                    raise
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        return StoredArtifact(key=key, sha256=digest, size=len(data))

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise IngestionFailure(IngestionErrorCode.UPLOAD_NOT_FOUND, f"artifact {key!r} not found")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> bool:
        path = self._path(key)
        if path.is_file():
            path.unlink()
            return True
        return False

    def list(self, prefix: str = "") -> list[str]:
        base = self._path(prefix) if prefix else self.root
        if not base.exists():
            return []
        keys: list[str] = []
        for path in base.rglob("*"):
            if path.is_file():
                keys.append(path.relative_to(self.root).as_posix())
        return sorted(keys)

    def verify(self, key: str, expected_sha256: str) -> bool:
        return sha256_hex(self.get(key)) == expected_sha256


class MemoryStorage:
    """In-memory StorageBackend for tests."""

    name = "memory"

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}
        self._lock = threading.Lock()

    def put(self, key: str, data: bytes) -> StoredArtifact:
        with self._lock:
            self._data[key] = bytes(data)
        return StoredArtifact(key=key, sha256=sha256_hex(data), size=len(data))

    def get(self, key: str) -> bytes:
        try:
            return self._data[key]
        except KeyError:
            raise IngestionFailure(
                IngestionErrorCode.UPLOAD_NOT_FOUND, f"artifact {key!r} not found"
            ) from None

    def exists(self, key: str) -> bool:
        return key in self._data

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def list(self, prefix: str = "") -> list[str]:
        return sorted(k for k in self._data if k.startswith(prefix))


def build_storage(settings: Any) -> StorageBackend:
    if settings.storage_backend == "memory":
        return MemoryStorage()
    if settings.storage_backend == "local":
        return LocalFilesystemStorage(settings.storage_root)
    if settings.storage_backend == "s3":
        raise IngestionFailure(
            IngestionErrorCode.ADAPTER_ERROR,
            "s3 storage is a documented seam: implement StorageBackend against your S3 "
            "client and wire it in build_storage (see README 'Storage').",
        )
    raise IngestionFailure(
        IngestionErrorCode.ADAPTER_ERROR, f"unknown storage backend {settings.storage_backend!r}"
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Deterministic JSON used for hashing and artifact content."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
