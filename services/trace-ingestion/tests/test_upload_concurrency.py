from __future__ import annotations

import threading

from tracewarden_ingestion.storage import MemoryStorage
from tracewarden_ingestion.uploads import UploadManager


class BlockingUploadStorage(MemoryStorage):
    def __init__(self):
        super().__init__()
        self.put_started = threading.Event()
        self.release_put = threading.Event()

    def put(self, key: str, data: bytes):
        if "/_uploads/" in key:
            self.put_started.set()
            if not self.release_put.wait(timeout=2):
                raise TimeoutError("test did not release the blocked upload write")
        return super().put(key, data)


def test_complete_waits_for_an_inflight_append_and_returns_all_bytes():
    storage = BlockingUploadStorage()
    manager = UploadManager(storage, default_max_bytes=1024, chunk_limit=1024)
    session = manager.create("tenant-a", total_bytes=4)
    append_errors = []
    complete_errors = []
    complete_result = []
    complete_started = threading.Event()
    complete_finished = threading.Event()

    def append_chunk():
        try:
            manager.append(session.upload_id, b"data", tenant_id="tenant-a")
        except Exception as exc:  # noqa: BLE001 - captured for the assertion thread
            append_errors.append(exc)

    def complete_upload():
        complete_started.set()
        try:
            complete_result.append(
                manager.complete(session.upload_id, tenant_id="tenant-a")
            )
        except Exception as exc:  # noqa: BLE001 - captured for the assertion thread
            complete_errors.append(exc)
        finally:
            complete_finished.set()

    append_thread = threading.Thread(target=append_chunk)
    complete_thread = threading.Thread(target=complete_upload)
    try:
        append_thread.start()
        assert storage.put_started.wait(timeout=1)
        complete_thread.start()
        assert complete_started.wait(timeout=1)
        assert not complete_finished.wait(timeout=0.1)
    finally:
        storage.release_put.set()
        append_thread.join(timeout=2)
        if complete_thread.ident is not None:
            complete_thread.join(timeout=2)

    assert not append_errors
    assert not complete_errors
    assert complete_result[0][0] == b"data"