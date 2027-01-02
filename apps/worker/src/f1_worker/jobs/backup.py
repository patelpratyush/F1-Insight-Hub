"""Daily logical backup: pg_dump (custom format) of the whole database, incl. the `auth` schema
(Better Auth users), uploaded to object storage (R2 in prod) with date-based retention."""

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy.engine import make_url

PREFIX = "backups/"
_KEY_DATE = re.compile(r"^backups/(\d{4})/(\d{2})/(\d{2})/")
_URL = re.compile(r"postgres(?:ql)?(?:\+\w+)?://\S+")


class BackupStore(Protocol):
    def put_file(self, key: str, path: Path) -> None: ...

    def list_prefix(self, prefix: str) -> list[str]: ...

    def delete(self, key: str) -> None: ...


class BackupError(RuntimeError):
    pass


@dataclass
class BackupResult:
    key: str
    size_bytes: int
    duration_s: float
    deleted: list[str] = field(default_factory=list)


def libpq_url(database_url: str) -> tuple[str, str | None]:
    """SQLAlchemy asyncpg URL -> (libpq URL without the password, password)."""
    url = make_url(database_url)
    query = dict(url.query)
    ssl = query.pop("ssl", None)  # asyncpg spelling; libpq wants sslmode
    query.pop("pooler", None)  # ours, see f1_db.session
    if ssl is not None and "sslmode" not in query:
        query["sslmode"] = ssl
    bare = url._replace(drivername="postgresql", password=None).set(query=query)
    return bare.render_as_string(hide_password=False), url.password


def redact(text: str, password: str | None) -> str:
    text = _URL.sub("postgresql://***", text)
    return text.replace(password, "***") if password else text


def run_pg_tool(argv: list[str], database_url: str, timeout: float) -> None:
    """Run pg_dump/pg_restore with `--dbname`; password via PGPASSWORD so it stays out of argv."""
    url, password = libpq_url(database_url)
    env = {**os.environ, **({"PGPASSWORD": password} if password else {})}
    name = Path(argv[0]).name
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [*argv, f"--dbname={url}"], env=env, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        # from None: the TimeoutExpired repr carries the argv, which includes the URL.
        raise BackupError(f"{name} timed out after {timeout}s") from None
    if proc.returncode != 0:
        raise BackupError(
            f"{name} failed (exit {proc.returncode}): {redact(proc.stderr, password)}"
        )


# Backups from before this day are the originals from the time on Railway, which exist nowhere else.
# They are never removed here. About 6 MB each.
ARCHIVE_BEFORE = date(2027, 1, 1)


def key_date(key: str) -> date | None:
    m = _KEY_DATE.match(key)
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def run_backup(
    store: BackupStore,
    database_url: str,
    now: datetime,
    retention_days: int = 30,
    pg_dump: str = "pg_dump",
    timeout: float = 3600,
) -> BackupResult:
    started = time.monotonic()
    key = f"{PREFIX}{now:%Y/%m/%d}/f1-{now:%Y%m%dT%H%M%SZ}.dump"
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "f1.dump"
        argv = [pg_dump, "--format=custom", "--no-owner", "--no-privileges", f"--file={dump}"]
        run_pg_tool(argv, database_url, timeout)
        size = dump.stat().st_size
        store.put_file(key, dump)
    cutoff = now.date() - timedelta(days=retention_days)
    deleted = []
    for old in store.list_prefix(PREFIX):
        d = key_date(old)
        if d is not None and ARCHIVE_BEFORE <= d < cutoff:
            store.delete(old)
            deleted.append(old)
    return BackupResult(key, size, round(time.monotonic() - started, 2), deleted)
