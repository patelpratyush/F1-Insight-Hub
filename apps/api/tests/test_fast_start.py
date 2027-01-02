"""The packed translations that a start on Vercel uses (f1_api/fast_start.py)."""

import subprocess
import sys
from pathlib import Path

import pytest

PACK = """
import sys; from pathlib import Path
from f1_api import fast_start
sys.path.insert(0, sys.argv[1])
import shop.till, shop
print(fast_start.pack(Path(sys.argv[1]), Path(sys.argv[2])))
"""
USE = """
import sys; from pathlib import Path
from f1_api import fast_start
sys.path.insert(0, sys.argv[1])
import importlib.util; importlib.util.find_spec("shop")  # Python has looked there before
print(fast_start.use(Path(sys.argv[1]), Path(sys.argv[2])))
import shop.till, shop.late
print(shop.till.price(), shop.late.NAME, shop.till.__file__, shop.till.price.__code__.co_filename)
"""


def run(code: str, *args: Path) -> list[str]:
    command = [sys.executable, "-B", "-c", code, *map(str, args)]
    done = subprocess.run(command, capture_output=True, text=True, check=True)  # noqa: S603
    return done.stdout.splitlines()


@pytest.fixture
def packed(tmp_path: Path) -> tuple[Path, Path]:
    packages, file = tmp_path / "_vendor", tmp_path / "compiled.bin"
    (packages / "shop").mkdir(parents=True)
    (packages / "shop/__init__.py").write_text("")
    (packages / "shop/late.py").write_text("NAME = 'not loaded while packing'\n")
    (packages / "shop/till.py").write_text("def price() -> int:\n    return 1\n")
    assert run(PACK, packages, file) == ["2"]
    # Only to show below which of the two is used. In a deployment both are the same.
    (packages / "shop/till.py").write_text("def price() -> int:\n    return 2\n")
    return packages, file


def test_uses_what_was_packed_and_the_source_for_the_rest(packed: tuple[Path, Path]) -> None:
    packages, file = packed
    assert run(USE, packages, file) == [
        "True",
        f"1 not loaded while packing {packages}/shop/till.py shop/till.py",
    ]


@pytest.mark.parametrize("change", ["missing", "another Python"])
def test_starts_from_the_sources_otherwise(packed: tuple[Path, Path], change: str) -> None:
    packages, file = packed
    if change == "missing":
        file.unlink()
    else:
        file.write_bytes(b"\0\0\r\n" + file.read_bytes()[4:])
    used, result = run(USE, packages, file)
    assert used == "False"
    assert result.startswith("2 not loaded while packing ")
