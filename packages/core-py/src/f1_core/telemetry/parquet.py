"""A reader for the lap files our worker writes, so serving them doesn't need Arrow (165 MB, more
than the rest of the API together).

It reads what `pyarrow.parquet.write_table` makes of a flat table of floats, integers and booleans:
zstd or no compression, version 1 data pages, plain or dictionary encoding, no nulls. Anything else
raises ValueError. A test checks it against Arrow itself.
"""

import struct
import sys
from typing import Any

import numpy as np

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd

MAGIC = b"PAR1"
BOOLEAN = 0
DTYPES = {1: "<i4", 2: "<i8", 4: "<f4", 5: "<f8"}  # INT32, INT64, FLOAT, DOUBLE
PLAIN, PLAIN_DICTIONARY, RLE, RLE_DICTIONARY = 0, 2, 3, 8
UNCOMPRESSED, ZSTD = 0, 6
DATA_PAGE, DICTIONARY_PAGE = 0, 2
MAX_PAGE = 16 * 1024 * 1024  # a lap has 500 rows; this only stops a corrupt size


class _Thrift:
    """Parquet's headers are Thrift "compact protocol" structs: field number to value."""

    def __init__(self, data: bytes, at: int = 0) -> None:
        self.data, self.at = data, at

    def varint(self) -> int:
        out = shift = 0
        while True:
            byte = self.data[self.at]
            self.at += 1
            out |= (byte & 0x7F) << shift
            if byte < 0x80:
                return out
            shift += 7

    def integer(self) -> int:
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def value(self, kind: int) -> Any:
        if kind in (1, 2):
            return kind == 1
        if kind == 3:
            self.at += 1
            return self.data[self.at - 1]
        if kind in (4, 5, 6):
            return self.integer()
        if kind == 7:
            self.at += 8
            return struct.unpack_from("<d", self.data, self.at - 8)[0]
        if kind == 8:
            size = self.varint()
            self.at += size
            return self.data[self.at - size : self.at]
        if kind in (9, 10):
            head = self.data[self.at]
            self.at += 1
            count, inner = head >> 4, head & 0x0F
            if count == 15:
                count = self.varint()
            if inner in (1, 2):  # booleans in a list take a byte each
                self.at += count
                return [b == 1 for b in self.data[self.at - count : self.at]]
            return [self.value(inner) for _ in range(count)]
        if kind == 12:
            return self.struct()
        raise ValueError(f"unexpected Thrift type {kind}")

    def struct(self) -> dict[int, Any]:
        out: dict[int, Any] = {}
        field = 0
        while head := self.data[self.at]:
            self.at += 1
            field = field + (head >> 4) if head >> 4 else self.integer()
            out[field] = self.value(head & 0x0F)
        self.at += 1
        return out


def _rle(data: bytes, at: int, width: int, count: int) -> np.ndarray:
    """Runs of one repeated value mixed with bit-packed groups of eight."""
    out: list[np.ndarray] = []
    have = 0
    size = (width + 7) // 8
    r = _Thrift(data, at)
    while have < count:
        head = r.varint()
        if head & 1:
            n, length = (head >> 1) * 8, (head >> 1) * width
            bits = np.unpackbits(np.frombuffer(data, np.uint8, length, r.at), bitorder="little")
            r.at += length
            got = bits.reshape(n, width) @ (1 << np.arange(width, dtype=np.int64))
        else:
            n = head >> 1
            got = np.full(n, int.from_bytes(data[r.at : r.at + size], "little"), np.int64)
            r.at += size
        if n == 0:
            raise ValueError("empty run")
        out.append(got)
        have += n
    return np.concatenate(out)[:count] if out else np.zeros(0, np.int64)


def _page(codec: int, raw: bytes, size: int) -> bytes:
    if codec == UNCOMPRESSED:
        return raw
    if codec != ZSTD or not 0 <= size <= MAX_PAGE:
        raise ValueError(f"unsupported compression {codec} or page size {size}")
    return zstd.ZstdDecompressor().decompress(raw, max_length=size)


def _column(data: bytes, meta: dict[int, Any], optional: bool) -> np.ndarray:
    kind, codec, total = meta[1], meta[4], meta[5]
    if kind != BOOLEAN and kind not in DTYPES:
        raise ValueError(f"unsupported column type {kind}")
    r = _Thrift(data, meta.get(11, meta[9]))  # the dictionary page comes first when there is one
    dictionary: np.ndarray | None = None
    parts: list[np.ndarray] = []
    have = 0
    while have < total:
        head = r.struct()
        raw = data[r.at : r.at + head[3]]
        r.at += head[3]
        body = _page(codec, raw, head[2])
        if head[1] == DICTIONARY_PAGE and kind != BOOLEAN:
            dictionary = np.frombuffer(body, DTYPES[kind], head[7][1])
            continue
        if head[1] != DATA_PAGE:
            raise ValueError(f"unsupported page type {head[1]}")
        count, encoding = head[5][1], head[5][2]
        at = 0
        if optional:  # one level per row: 1 where there is a value
            size = int.from_bytes(body[:4], "little")
            if not np.all(_rle(body, 4, 1, count) == 1):
                raise ValueError("missing values are not supported")
            at = 4 + size
        if encoding in (PLAIN_DICTIONARY, RLE_DICTIONARY) and dictionary is not None:
            width = body[at]
            index = _rle(body, at + 1, width, count) if width else np.zeros(count, np.int64)
            parts.append(dictionary[index])
        elif encoding == PLAIN and kind == BOOLEAN:
            packed = np.frombuffer(body, np.uint8, (count + 7) // 8, at)
            parts.append(np.unpackbits(packed, bitorder="little")[:count].astype(bool))
        elif encoding == RLE and kind == BOOLEAN:
            parts.append(_rle(body, at + 4, 1, count).astype(bool))
        elif encoding == PLAIN:
            parts.append(np.frombuffer(body, DTYPES[kind], count, at))
        else:
            raise ValueError(f"unsupported encoding {encoding}")
        have += count
    return np.concatenate(parts) if parts else np.zeros(0)


def read_columns(data: bytes) -> dict[str, np.ndarray]:
    """Every column of a lap file by name."""
    if len(data) < 12 or data[:4] != MAGIC or data[-4:] != MAGIC:
        raise ValueError("not a Parquet file")
    try:
        footer = int.from_bytes(data[-8:-4], "little")
        meta = _Thrift(data, len(data) - 8 - footer).struct()
        optional = {f[4].decode(): f.get(3) == 1 for f in meta[2][1:]}
        columns: dict[str, list[np.ndarray]] = {name: [] for name in optional}
        for group in meta[4]:
            for chunk in group[1]:
                name = chunk[3][3][0].decode()
                columns[name].append(_column(data, chunk[3], optional[name]))
        return {name: np.concatenate(parts) for name, parts in columns.items()}
    except (IndexError, KeyError, TypeError, struct.error, zstd.ZstdError) as exc:
        raise ValueError("damaged Parquet file") from exc
