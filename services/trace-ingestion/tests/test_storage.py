"""Storage backend and artifact writer tests."""

from __future__ import annotations

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from tracewarden_ingestion.codes import IngestionFailure
from tracewarden_ingestion.storage import (
    LocalFilesystemStorage,
    MemoryStorage,
    canonical_json_bytes,
    safe_segment,
)


@pytest.fixture(params=["local", "memory"])
def backend(request, tmp_path):
    if request.param == "local":
        return LocalFilesystemStorage(tmp_path / "artifacts")
    return MemoryStorage()


def test_put_get_roundtrip_with_sha256(backend):
    data = b'{"hello": "world"}'
    stored = backend.put("tenant-a/trace-1/artifact.json", data)
    assert stored.sha256 == hashlib.sha256(data).hexdigest()
    assert stored.size == len(data)
    assert backend.exists(stored.key)
    assert backend.get(stored.key) == data
    assert backend.list("tenant-a/") == [stored.key]


def test_delete(backend):
    stored = backend.put("t/a.json", b"x")
    assert backend.delete(stored.key) is True
    assert backend.delete(stored.key) is False
    assert backend.exists(stored.key) is False


def test_get_missing_is_cataloged(backend):
    with pytest.raises(IngestionFailure) as info:
        backend.get("missing/key.json")
    assert info.value.code.value == "TW-ING-011"


def test_tenant_scoping_local(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    storage.put("tenant-a/t1/x.json", b"a")
    storage.put("tenant-b/t1/x.json", b"b")
    assert storage.list("tenant-a/") == ["tenant-a/t1/x.json"]
    assert storage.list("tenant-b/") == ["tenant-b/t1/x.json"]
    assert (tmp_path / "tenant-a" / "t1" / "x.json").read_bytes() == b"a"


def test_path_traversal_rejected_local(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    with pytest.raises(IngestionFailure):
        storage.put("../escape.json", b"x")
    assert not (tmp_path.parent / "escape.json").exists()


def test_safe_segment():
    assert safe_segment("../../etc") == ".._.._etc"[:128] or ".." not in safe_segment("../../etc").split("/")
    assert "/" not in safe_segment("a/b")
    assert "\\" not in safe_segment("a\\b")
    assert safe_segment("") == "_"
    assert safe_segment("..") == "_"


def test_atomic_write_leaves_no_temp_files(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    storage.put("t/a.json", b"x")
    files = [p.name for p in tmp_path.rglob("*") if p.is_file()]
    assert files == ["a.json"]


def test_canonical_json_is_deterministic():
    a = canonical_json_bytes({"b": 1, "a": [1, 2]})
    b = canonical_json_bytes({"a": [1, 2], "b": 1})
    assert a == b == b'{"a":[1,2],"b":1}'


def test_s3_seam_is_documented_failure(settings):
    from tracewarden_ingestion.storage import build_storage

    settings.storage_backend = "s3"
    with pytest.raises(IngestionFailure) as info:
        build_storage(settings)
    assert "seam" in info.value.detail


def test_atomic_writes_use_unique_temp_files_across_replicas(tmp_path, monkeypatch):
    import tracewarden_ingestion.storage as storage_module

    storage = LocalFilesystemStorage(tmp_path)
    open_barrier = threading.Barrier(2)
    replace_barrier = threading.Barrier(2)
    observed_temp_paths = []
    observed_lock = threading.Lock()
    real_open = open
    real_replace = storage_module.os.replace

    monkeypatch.setattr(storage, "_writer_identity", lambda: "101-202")

    def synchronized_open(path, mode="r", *args, **kwargs):
        if ".tmp-" in str(path):
            with observed_lock:
                observed_temp_paths.append(str(path))
            open_barrier.wait(timeout=2)
        return real_open(path, mode, *args, **kwargs)

    def synchronized_replace(source, destination):
        replace_barrier.wait(timeout=2)
        return real_replace(source, destination)

    monkeypatch.setattr(storage_module, "open", synchronized_open, raising=False)
    monkeypatch.setattr(storage_module.os, "replace", synchronized_replace)
    payloads = (b"same-content" * 512, b"same-content" * 512)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda payload: storage.put("tenant/trace/artifact.json", payload), payloads)
        )

    assert len({path for path in observed_temp_paths}) == 2
    assert {result.sha256 for result in results} == {
        hashlib.sha256(payload).hexdigest() for payload in payloads
    }
    assert storage.get("tenant/trace/artifact.json") in payloads
