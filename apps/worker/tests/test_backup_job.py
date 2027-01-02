import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import structlog
from f1_worker.jobs.backup import BackupError, libpq_url, run_backup
from f1_worker.settings import WorkerSettings, backup_task

NOW = datetime(2026, 12, 13, 2, 15, 7, tzinfo=UTC)
URL = "postgresql+asyncpg://f1:s3cret-pw@db.internal:5432/f1"


class MemoryStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_file(self, key: str, path: Path) -> None:
        self.objects[key] = path.read_bytes()

    def list_prefix(self, prefix: str) -> list[str]:
        return sorted(k for k in self.objects if k.startswith(prefix))

    def delete(self, key: str) -> None:
        del self.objects[key]


def fake_pg_dump(tmp_path: Path, body: str) -> str:
    script = tmp_path / "pg_dump"
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(0o755)
    return str(script)


# Writes "DUMP" to --file and records its argv and PGPASSWORD next to itself.
OK_DUMP = (
    'echo "$@" > "$(dirname "$0")/argv"\n'
    'echo "$PGPASSWORD" > "$(dirname "$0")/pw"\n'
    'for a in "$@"; do case $a in --file=*) printf DUMP > "${a#--file=}";; esac; done\n'
)


def test_libpq_url_drops_driver_and_password_and_maps_ssl() -> None:
    url, password = libpq_url("postgresql+asyncpg://u:p%40ss@h:5432/db?ssl=require")
    assert url == "postgresql://u@h:5432/db?sslmode=require"
    assert password == "p@ss"  # noqa: S105 - test literal


def test_uploads_dump_under_dated_key_with_password_out_of_argv(tmp_path: Path) -> None:
    store = MemoryStore()
    result = run_backup(store, URL, NOW, pg_dump=fake_pg_dump(tmp_path, OK_DUMP))
    assert result.key == "backups/2026/12/13/f1-20261213T021507Z.dump"
    assert store.objects == {result.key: b"DUMP"}
    assert result.size_bytes == 4
    argv = (tmp_path / "argv").read_text()
    assert "--format=custom" in argv and "--no-owner" in argv and "--no-privileges" in argv
    assert "postgresql://f1@db.internal:5432/f1" in argv and "s3cret" not in argv
    assert (tmp_path / "pw").read_text().strip() == "s3cret-pw"


def test_retention_deletes_only_backups_older_than_30_days(tmp_path: Path) -> None:
    store = MemoryStore()
    now = datetime(2027, 3, 13, 2, 15, 7, tzinfo=UTC)
    keep = [
        "backups/2027/02/11/f1-20270211T021500Z.dump",  # exactly 30 days: kept
        "backups/2027/03/12/f1-20270312T021500Z.dump",
        "backups/README.txt",  # no date in key: never touched
        "telemetry/2020/1/R/1/x.parquet",
    ]
    old = ["backups/2027/02/10/f1-20270210T021500Z.dump", "backups/2027/01/01/f1-x.dump"]
    for k in keep + old:
        store.objects[k] = b"x"
    result = run_backup(store, URL, now, pg_dump=fake_pg_dump(tmp_path, OK_DUMP))
    assert sorted(result.deleted) == sorted(old)
    assert set(store.objects) == {*keep, result.key}


def test_the_originals_from_2026_are_never_removed(tmp_path: Path) -> None:
    store = MemoryStore()
    originals = [
        "backups/2026/12/01/f1-20261201T021500Z.dump",
        "backups/2026/12/19/f1-20261219T021500Z.dump",
        "backups/2026/12/31/f1-20261231T190011Z.dump",
    ]
    old = "backups/2027/01/01/f1-20270101T205605Z.dump"
    recent = "backups/2027/05/20/f1-20270520T021500Z.dump"
    for k in [*originals, old, recent]:
        store.objects[k] = b"x"
    for now in (datetime(2027, 1, 13, tzinfo=UTC), datetime(2027, 6, 1, tzinfo=UTC)):
        result = run_backup(store, URL, now, pg_dump=fake_pg_dump(tmp_path, OK_DUMP))
        assert set(originals) <= set(store.objects)
    assert result.deleted == [old, "backups/2027/01/13/f1-20270113T000000Z.dump"]
    assert recent in store.objects


def test_pg_dump_failure_raises_with_redacted_message(tmp_path: Path) -> None:
    store = MemoryStore()
    script = fake_pg_dump(
        tmp_path,
        'echo "connection to postgresql://f1:s3cret-pw@db.internal/f1 failed;'
        ' password s3cret-pw rejected" >&2\nexit 2\n',
    )
    with pytest.raises(BackupError) as exc:
        run_backup(store, URL, NOW, pg_dump=script)
    msg = str(exc.value)
    assert "exit 2" in msg and "rejected" in msg
    assert "s3cret" not in msg
    assert store.objects == {}


def test_pg_dump_timeout_raises(tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="timed out"):
        run_backup(
            MemoryStore(), URL, NOW, pg_dump=fake_pg_dump(tmp_path, "sleep 5\n"), timeout=0.5
        )


@pytest.mark.parametrize(
    "ctx",
    [
        {"store": None, "backup_enabled": True},
        {"store": MemoryStore(), "backup_enabled": False},
    ],
    ids=["no-object-storage", "flag-off"],
)
async def test_backup_task_disabled_unless_store_and_flag(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*a: object, **k: object) -> None:
        raise AssertionError("run_backup must not run")

    monkeypatch.setattr("f1_worker.settings.run_backup", boom)
    with structlog.testing.capture_logs() as logs:
        assert await backup_task({**ctx, "database_url": URL}) is None
    assert any(e["event"] == "backup_disabled" for e in logs)


def test_backup_cron_daily_0215_unique_and_registered() -> None:
    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is backup_task)
    assert job.hour == {2} and job.minute == {15} and job.unique is True
    assert "backup_task" in {getattr(f, "name", "") for f in WorkerSettings.functions}


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="pg_dump not on PATH")
def test_round_trip_real_pg_dump_includes_auth_schema(pg_url: str, tmp_path: Path) -> None:
    store = MemoryStore()
    result = run_backup(store, pg_url, NOW)
    dump = tmp_path / "x.dump"
    dump.write_bytes(store.objects[result.key])
    toc = subprocess.run(  # noqa: S603 - fixed argv
        ["pg_restore", "--list", str(dump)],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "SCHEMA - auth" in toc
    assert "TABLE DATA public alembic_version" in toc
