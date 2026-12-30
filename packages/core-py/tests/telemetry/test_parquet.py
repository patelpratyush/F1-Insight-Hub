import io

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from f1_core.telemetry.parquet import read_columns
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra import numpy as npst


def written(columns: dict[str, np.ndarray], **options: object) -> bytes:
    buf = io.BytesIO()
    pq.write_table(pa.table(columns), buf, **{"compression": "zstd", **options})
    return buf.getvalue()


def same(columns: dict[str, np.ndarray], **options: object) -> None:
    out = read_columns(written(columns, **options))
    assert list(out) == list(columns)
    for name, values in columns.items():
        assert out[name].dtype == values.dtype
        np.testing.assert_array_equal(out[name], values)


rows = st.integers(1, 1200)


@settings(max_examples=60, deadline=None)
@given(st.data(), rows)
def test_reads_what_arrow_writes(data: st.DataObject, n: int) -> None:
    few = st.integers(0, 8)  # repeats: dictionary pages with short and long runs
    same(
        {
            "speed": data.draw(npst.arrays(np.float64, n, elements=st.floats(-1e6, 1e6))),
            "gear": data.draw(npst.arrays(np.int64, n, elements=few)),
            "brake": data.draw(npst.arrays(np.bool_, n)),
        }
    )


@pytest.mark.parametrize("dictionary", [True, False])
@pytest.mark.parametrize("compression", ["zstd", "none"])
def test_options_and_several_pages_and_groups(dictionary: bool, compression: str) -> None:
    n = 9000
    columns = {
        "a": np.sin(np.arange(n) / 50),
        "b": np.arange(n, dtype=np.int32) // 700,
        "c": np.arange(n) % 97 < 40,
        "d": (np.arange(n) % 5).astype(np.float32),
    }
    same(
        columns,
        use_dictionary=dictionary,
        compression=compression,
        data_page_size=2048,
        row_group_size=4000,
    )


def test_a_constant_column() -> None:
    same({"flat": np.full(500, 7, np.int64), "off": np.zeros(500, bool)})


def test_refuses_what_it_does_not_read() -> None:
    good = written({"a": np.arange(500) * 1.5})
    buf = io.BytesIO()
    pq.write_table(pa.table({"a": pa.array([1.0, None])}), buf)
    snappy = written({"a": np.arange(500) * 1.5}, compression="snappy")
    text = written({"a": np.array(["x", "y"])})
    for bad in (b"", b"PAR1", good[:-4], snappy, text, buf.getvalue(), good[:200] + good[-260:]):
        with pytest.raises(ValueError, match=r"."):
            read_columns(bad)
