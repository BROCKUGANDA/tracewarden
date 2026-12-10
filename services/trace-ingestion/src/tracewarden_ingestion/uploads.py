"""Resumable, streaming uploads.

A client creates a session (declaring an optional total size and sha256),
appends byte chunks at increasing offsets, and completes the session. The
payload bytes live in a staging area inside the StorageBackend until
completion, then the assembled payload is handed back and the staging
artifacts are deleted - an aborted or expired session is garbage-collected,
so no orphaned artifacts remain.

Session metadata is held in process memory; only the chunk bytes are stored in
the StorageBackend. Sessions therefore do not survive a process restart.
"""

from __future__ import annotations

import hashlib
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from .codes import IngestionErrorCode, IngestionFailure
from .storage import StorageBackend, safe_segment


@dataclass
class UploadSession:
    upload_id: str
    tenant_id: str
    created_at: float
    expires_at: float
    total_bytes: int | None = None
    expected_sha256: str | None = None
    adapter: str | None = None
    max_bytes: int | None = None
    chunks: list[dict[str, Any]] = field(default_factory=list)
    completed: bool = False
    artifact_sha256: str | None = None
    payload_key: str | None = None

    @property
    def offset(self) -> int:
        return sum(c["size"] for c in self.chunks)


class UploadManager:
    def __init__(
        self,
        storage: StorageBackend,
        *,
        ttl_seconds: int = 3600,
        default_max_bytes: int = 8 * 1024 * 1024,
        chunk_limit: int | None = None,
        clock=time.time,
    ):
        self.storage = storage
        self.ttl_seconds = ttl_seconds
        self.default_max_bytes = default_max_bytes
        self.chunk_limit = chunk_limit
        self._clock = clock
        self._sessions: dict[str, UploadSession] = {}
        self._lock = threading.RLock()

    # --- lifecycle --------------------------------------------------------
    def create(
        self,
        tenant_id: str,
        *,
        total_bytes: int | None = None,
        sha256: str | None = None,
        adapter: str | None = None,
        max_bytes: int | None = None,
    ) -> UploadSession:
        if total_bytes is not None and total_bytes < 0:
            raise IngestionFailure(IngestionErrorCode.INVALID_ENVELOPE, "total_bytes must be >= 0")
        limit = max_bytes or self.default_max_bytes
        if total_bytes is not None and total_bytes > limit:
            raise IngestionFailure(
                IngestionErrorCode.UPLOAD_TOO_LARGE,
                f"declared {total_bytes} bytes exceeds limit {limit}",
            )
        now = self._clock()
        session = UploadSession(
            upload_id="upl_" + uuid.uuid4().hex,
            tenant_id=tenant_id,
            created_at=now,
            expires_at=now + self.ttl_seconds,
            total_bytes=total_bytes,
            expected_sha256=sha256,
            adapter=adapter,
            max_bytes=limit,
        )
        with self._lock:
            self._sessions[session.upload_id] = session
        return session

    def get(self, upload_id: str, *, tenant_id: str) -> UploadSession:
        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None or session.tenant_id != tenant_id:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_NOT_FOUND, f"upload {upload_id!r} not found"
                )
            if not session.completed and self._clock() > session.expires_at:
                self._abort_locked(session)
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_EXPIRED, f"upload {upload_id!r} expired"
                )
            return session

    def append(
        self,
        upload_id: str,
        data: bytes,
        *,
        tenant_id: str,
        offset: int | None = None,
    ) -> UploadSession:
        with self._lock:
            session = self.get(upload_id, tenant_id=tenant_id)
            if session.completed:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_INCOMPLETE,
                    f"upload {upload_id!r} is already completed",
                )
            current = session.offset
            if offset is not None and offset != current:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_OFFSET_MISMATCH,
                    f"chunk starts at {offset} but upload is at offset {current}",
                )
            if not data:
                return session
            if self.chunk_limit is not None and len(data) > self.chunk_limit:
                raise IngestionFailure(
                    IngestionErrorCode.PAYLOAD_TOO_LARGE,
                    f"chunk of {len(data)} bytes exceeds chunk limit {self.chunk_limit}",
                )
            limit = session.max_bytes or self.default_max_bytes
            if current + len(data) > limit:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_TOO_LARGE,
                    f"upload would reach {current + len(data)} bytes, limit {limit}",
                )
            if session.total_bytes is not None and current + len(data) > session.total_bytes:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_OFFSET_MISMATCH,
                    f"upload would exceed declared total of {session.total_bytes} bytes",
                )
            index = len(session.chunks)
            key = self._chunk_key(session, index)
            stored = self.storage.put(key, data)
            session.chunks.append({"index": index, "key": key, "size": len(data), "sha256": stored.sha256})
            return session

    def complete(self, upload_id: str, *, tenant_id: str) -> tuple[bytes, UploadSession]:
        with self._lock:
            session = self.get(upload_id, tenant_id=tenant_id)
            if session.completed:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_INCOMPLETE,
                    f"upload {upload_id!r} is already completed",
                )
            if session.total_bytes is not None and session.offset != session.total_bytes:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_INCOMPLETE,
                    f"received {session.offset} of {session.total_bytes} bytes",
                )
            payload = b"".join(self.storage.get(c["key"]) for c in session.chunks)
            digest = hashlib.sha256(payload).hexdigest()
            if session.expected_sha256 and digest != session.expected_sha256:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_CHECKSUM_MISMATCH,
                    f"sha256 {digest} != declared {session.expected_sha256}",
                )
            session.completed = True
            session.artifact_sha256 = digest
            return payload, session

    def abort(self, upload_id: str, *, tenant_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None:
                return False
            if session.tenant_id != tenant_id:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_NOT_FOUND, f"upload {upload_id!r} not found"
                )
            self._abort_locked(session)
            return True

    def _abort_locked(self, session: UploadSession) -> None:
        if self._sessions.get(session.upload_id) is not session:
            return
        del self._sessions[session.upload_id]
        for chunk in session.chunks:
            self.storage.delete(chunk["key"])

    def sweep_expired(self) -> int:
        """Delete staging artifacts of expired sessions (no orphans)."""
        now = self._clock()
        with self._lock:
            expired = [
                session for session in self._sessions.values()
                if not session.completed and now > session.expires_at
            ]
            for session in expired:
                self._abort_locked(session)
            return len(expired)

    # --- helpers ----------------------------------------------------------
    @staticmethod
    def _chunk_key(session: UploadSession, index: int) -> str:
        return (
            f"{safe_segment(session.tenant_id)}/_uploads/{safe_segment(session.upload_id)}/"
            f"chunk-{index:06d}"
        )

    def describe(self, session: UploadSession) -> dict[str, Any]:
        with self._lock:
            current = self._sessions.get(session.upload_id)
            if current is not session:
                raise IngestionFailure(
                    IngestionErrorCode.UPLOAD_NOT_FOUND,
                    f"upload {session.upload_id!r} not found",
                )
            return {
                "upload_id": session.upload_id,
                "offset": session.offset,
                "total_bytes": session.total_bytes,
                "expires_at": session.expires_at,
                "completed": session.completed,
                "sha256": session.artifact_sha256,
                "adapter": session.adapter,
            }
