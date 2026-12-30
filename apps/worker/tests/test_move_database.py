import importlib.util
import shutil
from argparse import Namespace
from pathlib import Path
from typing import Any

import pytest
from f1_db.session import make_engine
from sqlalchemy import text
from sqlalchemy.engine import make_url

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "move_database.py"
spec = importlib.util.spec_from_file_location("move_database", SCRIPT)
assert spec is not None and spec.loader is not None
move = importlib.util.module_from_spec(spec)
spec.loader.exec_module(move)


def args(**kw: Any) -> Namespace:
    return Namespace(**{"source_url": None, "backup": None, "dump": None, "keep": None, **kw})


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="needs the Postgres client tools")
async def test_copies_everything_once_into_an_empty_database(
    pg_url: str, seed_races: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    await seed_races({(2026, 1): {"R": [("a", "t", 1, "Finished"), ("b", "u", 2, "Finished")]}})
    admin = make_engine(pg_url)
    target = make_url(pg_url).set(database="moved").render_as_string(hide_password=False)
    async with admin.connect() as c:
        await c.execution_options(isolation_level="AUTOCOMMIT")
        await c.execute(text("create database moved"))
    try:
        keep = tmp_path / "f1.dump"
        assert await move.main(args(target_url=target, source_url=pg_url, keep=keep)) == 0
        assert await move.row_counts(target) == await move.row_counts(pg_url)
        assert (await move.row_counts(target))["public.session_results"] == 2
        assert keep.stat().st_mode & 0o077 == 0
        # A second try must not touch what is there.
        assert await move.main(args(target_url=target, dump=keep)) == 1
        out = capsys.readouterr().out
        assert "already has" in out
        assert f":{make_url(pg_url).password}@" not in out
    finally:
        async with admin.connect() as c:
            await c.execution_options(isolation_level="AUTOCOMMIT")
            await c.execute(text("drop database moved with (force)"))
        await admin.dispose()
