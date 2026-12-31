"""The parts of the restore drill that don't need pg_restore. The whole of it: restore-drill.yml."""

import asyncio
import importlib.util
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"


@pytest.fixture(scope="module")
def drill() -> Any:
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec = importlib.util.spec_from_file_location("verify_backup", SCRIPTS / "verify_backup.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SCRIPTS))


class NoBackups:
    def list_prefix(self, _prefix: str) -> list[str]:
        return ["backups/README.txt"]

    def get_file(self, _key: str, _path: Path) -> None:
        raise AssertionError("nothing to fetch")


def test_only_restores_into_a_database_on_this_machine(drill: Any) -> None:
    with pytest.raises(drill.CheckFailedError, match="on this machine"):
        asyncio.run(
            drill.verify(NoBackups(), "postgresql+asyncpg://u:p@db.example.com/x", "unused")
        )


async def test_wants_an_empty_database(drill: Any, pg_url: str) -> None:
    with pytest.raises(drill.CheckFailedError, match="isn't empty"):
        await drill.verify(NoBackups(), pg_url, pg_url)


@pytest.mark.parametrize(
    ("ours", "theirs", "verdict"),
    [
        ("aab", "aab", "same as production"),
        ("aab", "aabc", "all in production, which has newer rows too"),
        ("aab", "abc", "changed in production since the backup"),
    ],
)
def test_says_how_a_table_compares(drill: Any, ours: str, theirs: str, verdict: str) -> None:
    assert drill.compare(Counter(ours), Counter(theirs)) == verdict


def test_an_unexpected_error_is_named_but_not_quoted(
    drill: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fails(*_args: object) -> None:
        raise ValueError("Failing row contains (someone@example.com, hash), postgresql://u:pw@h/d")

    monkeypatch.setattr(drill, "verify", fails)
    monkeypatch.setenv("PRODUCTION_URL", "postgresql+asyncpg://u:pw@h/d")
    assert drill.main("postgresql+asyncpg://f1:f1@localhost/f1") == 1
    said = capsys.readouterr()
    assert said.out.startswith("FAIL  ValueError.") and said.err == ""
    assert not any(secret in said.out for secret in ("someone", "pw", "row"))
