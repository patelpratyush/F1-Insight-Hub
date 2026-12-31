from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from f1_db.storage import ObjectStore


async def test_roundtrip_bytes(store: ObjectStore) -> None:
    await store.aput_bytes("a/b.parquet", b"123", "application/octet-stream")
    assert store.exists("a/b.parquet")
    assert await store.aget_bytes("a/b.parquet") == b"123"


async def test_missing_key_exists_false_and_get_raises_keyerror(store: ObjectStore) -> None:
    assert not store.exists("nope")
    with pytest.raises(KeyError):
        await store.aget_bytes("nope")


async def test_put_is_idempotent_for_same_key(store: ObjectStore) -> None:
    await store.aput_bytes("k.parquet", b"v1", "application/octet-stream")
    await store.aput_bytes("k.parquet", b"v1", "application/octet-stream")
    assert store.list_prefix("") == ["k.parquet"]
    assert await store.aget_bytes("k.parquet") == b"v1"


def test_list_prefix_filters_and_pages(store: ObjectStore) -> None:
    for i in range(3):
        store.put_bytes(f"telemetry/2025/1/R/1/{i}.parquet", b"x", "application/octet-stream")
    store.put_bytes("other/x.parquet", b"x", "application/octet-stream")
    assert store.list_prefix("telemetry/2025/1/R/1/") == [
        f"telemetry/2025/1/R/1/{i}.parquet" for i in range(3)
    ]


def test_list_prefix_reads_every_page(store: ObjectStore) -> None:
    """One answer lists at most 1000 objects, and a race has more laps than that."""
    keys = [f"telemetry/2025/24/R/driver{i % 20}/{i}.v3.parquet" for i in range(1066)]
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda k: store.put_bytes(k, b"x", "application/octet-stream"), keys))
    store.put_bytes("telemetry/2025/24/Q/a/1.v3.parquet", b"x", "application/octet-stream")
    assert store.list_prefix("telemetry/2025/24/R/") == sorted(keys)


def test_put_file_get_file_and_delete(store: ObjectStore, tmp_path: Path) -> None:
    src = tmp_path / "in.dump"
    src.write_bytes(b"dump-bytes")
    store.put_file("backups/2026/12/13/f1.dump", src)
    out = tmp_path / "out.dump"
    store.get_file("backups/2026/12/13/f1.dump", out)
    assert out.read_bytes() == b"dump-bytes"
    store.delete("backups/2026/12/13/f1.dump")
    assert store.list_prefix("backups/") == []
