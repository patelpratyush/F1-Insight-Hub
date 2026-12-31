"""Restores the newest backup into an empty throwaway database, and compares it with the backup
itself and with production.

    S3_ENDPOINT=... S3_ACCESS_KEY=... S3_SECRET_KEY=... S3_BUCKET=... PRODUCTION_URL=... \\
    uv run python apps/worker/scripts/verify_backup.py \\
        --scratch-url postgresql+asyncpg://f1:f1@localhost:5432/f1

Made for a public log. It prints fixed phrases, table names, the backup's name and verdicts: no
row, no number of rows and no error text, as those can quote data or addresses. Backups are listed
and downloaded, nothing else; production is asked in transactions that can only read.
"""

import argparse
import asyncio
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Protocol

from f1_db.session import make_engine
from f1_db.storage import ObjectStore
from f1_worker.jobs.backup import PREFIX, key_date
from f1_worker.settings import Config
from move_database import (  # type: ignore[import-not-found]  # next to this file
    TABLES,
    dump_counts,
    restore,
)
from restore_drill import alembic_head  # type: ignore[import-not-found]
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection

LOCAL = {"localhost", "127.0.0.1", "::1"}
# What the schema consists of, as Postgres itself writes it down.
SCHEMA = {
    "columns": """select n.nspname || '.' || c.relname || '.' || a.attname || ' ' ||
            format_type(a.atttypid, a.atttypmod) || ' ' || a.attnotnull::text || ' ' ||
            coalesce(pg_get_expr(d.adbin, d.adrelid), '')
        from pg_attribute a join pg_class c on c.oid = a.attrelid
        join pg_namespace n on n.oid = c.relnamespace
        left join pg_attrdef d on d.adrelid = a.attrelid and d.adnum = a.attnum
        where a.attnum > 0 and not a.attisdropped and c.relkind in ('r', 'p')
            and n.nspname !~ '^(pg_|information_schema)'""",
    "constraints": """select n.nspname || '.' || c.relname || ' ' || k.conname || ' ' ||
            pg_get_constraintdef(k.oid) || ' ' || k.convalidated::text
        from pg_constraint k join pg_class c on c.oid = k.conrelid
        join pg_namespace n on n.oid = c.relnamespace
        where n.nspname !~ '^(pg_|information_schema)'""",
    "indexes": """select n.nspname || '.' || pg_get_indexdef(i.indexrelid) || ' ' ||
            i.indisvalid::text
        from pg_index i join pg_class c on c.oid = i.indrelid
        join pg_namespace n on n.oid = c.relnamespace
        where c.relkind in ('r', 'p') and n.nspname !~ '^(pg_|information_schema)'""",
}


class Backups(Protocol):
    """All that is asked of the storage: nothing here can change it."""

    def list_prefix(self, prefix: str) -> list[str]: ...

    def get_file(self, key: str, path: Path) -> None: ...


class CheckFailedError(Exception):
    """Its text is ours, so it can be printed."""


async def rows(c: AsyncConnection, sql: str) -> list[Any]:
    return list((await c.execute(text(sql))).all())


async def tables(c: AsyncConnection) -> list[tuple[str, str]]:
    return sorted((str(s), str(t)) for s, t in await rows(c, TABLES))


async def fingerprints(c: AsyncConnection, table: tuple[str, str]) -> Counter[str]:
    """One hash for each row. They are compared here and never leave this program."""
    schema, name = table
    found = await rows(c, f'select md5(t::text) from "{schema}"."{name}" t')  # noqa: S608
    return Counter(str(r[0]) for r in found)


def compare(ours: Counter[str], theirs: Counter[str]) -> str:
    if ours == theirs:
        return "same as production"
    if not ours - theirs:
        return "all in production, which has newer rows too"
    return "changed in production since the backup"


async def verify(store: Backups, scratch_url: str, production_url: str) -> None:
    url = make_url(scratch_url)
    if url.host not in LOCAL:
        raise CheckFailedError("the scratch database has to be on this machine")
    scratch, production = make_engine(scratch_url), make_engine(production_url)
    try:
        async with scratch.connect() as c:
            if await tables(c):
                raise CheckFailedError("the scratch database isn't empty")
        keys = [k for k in store.list_prefix(PREFIX) if k.endswith(".dump") and key_date(k)]
        if not keys:
            raise CheckFailedError("there is no backup")
        print(f"ok    newest backup: {max(keys)}")
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / "f1.dump"
            await asyncio.to_thread(store.get_file, max(keys), dump)
            expected = await asyncio.to_thread(dump_counts, dump)
            await asyncio.to_thread(restore, dump, scratch_url)
        print("ok    restored, with every foreign key checked by Postgres")

        async with scratch.connect() as ours, production.connect() as theirs:
            for c in (ours, theirs):  # one unchanging view of each, and no way to write
                await c.execute(text("set transaction isolation level repeatable read read only"))
                await c.execute(text("set local timezone = 'UTC'"))
            names = await tables(ours)
            restored = {f"{s}.{t}": await fingerprints(ours, (s, t)) for s, t in names}
            wrong = [
                t
                for t in sorted({*expected, *restored})
                if t not in restored or restored[t].total() != expected.get(t)
            ]
            if wrong:
                raise CheckFailedError(f"not as in the backup: {', '.join(wrong)}")
            print(f"ok    all {len(names)} tables hold every row of the backup")

            if names != await tables(theirs):
                raise CheckFailedError("production has other tables")
            for part, sql in SCHEMA.items():
                if Counter(await rows(ours, sql)) != Counter(await rows(theirs, sql)):
                    raise CheckFailedError(f"production has other {part}")
                print(f"ok    {part} as in production")
            version = "select version_num from alembic_version"
            if [r[0] for r in await rows(ours, version)] != [alembic_head()]:
                raise CheckFailedError("not the schema version of this code")
            print("ok    schema version of this code")

            lost = []
            for schema, name in names:
                now = await fingerprints(theirs, (schema, name))
                own = restored[f"{schema}.{name}"]
                if now and not own:
                    lost.append(f"{schema}.{name}")
                print(f"      {schema}.{name}: {compare(own, now)}")
            if lost:
                # Could also have got its first rows since: run it again after the next backup.
                raise CheckFailedError(f"empty here but not in production: {', '.join(lost)}")
    finally:
        await scratch.dispose()
        await production.dispose()


def main(scratch_url: str) -> int:
    try:
        cfg = Config()
        store = ObjectStore(
            cfg.s3_endpoint or None, cfg.s3_access_key, cfg.s3_secret_key, cfg.s3_bucket
        )
        asyncio.run(verify(store, scratch_url, os.environ["PRODUCTION_URL"]))
    except CheckFailedError as exc:
        print(f"FAIL  {exc}")
    except Exception as exc:
        # The kind only: the text may quote rows, addresses or credentials.
        print(f"FAIL  {type(exc).__name__}. Run it on your own computer to see more.")
    else:
        print("The backup can be restored.")
        return 0
    return 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--scratch-url", required=True, help="an empty database on this machine")
    sys.exit(main(p.parse_args().scratch_url))
