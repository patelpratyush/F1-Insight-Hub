import pytest
from f1_db.storage import ObjectStore


async def test_roundtrip_bytes(store: ObjectStore) -> None:
    await store.aput_bytes("a/b.parquet", b"123", "application/octet-stream")
    assert await store.aexists("a/b.parquet")
    assert await store.aget_bytes("a/b.parquet") == b"123"


async def test_missing_key_exists_false_and_get_raises_keyerror(store: ObjectStore) -> None:
    assert not await store.aexists("nope")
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
