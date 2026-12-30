"""Copy the whole database (app tables and the `auth` schema) to a new, empty one.

    uv run python apps/worker/scripts/move_database.py --target-url "$NEW_DATABASE_URL" \\
        --source-url "$OLD_DATABASE_URL"           # from a running database, which is only read
        | --backup [backups/2026/12/19/f1-....dump] # from object storage; the newest by default
        | --dump ./f1.dump                         # from a file

Use direct connection strings, not a provider's pooler. The target must be empty: this never drops
or overwrites anything. Afterwards the schema is brought up to date with Alembic and every table's
row count is compared with the dump. Tried on throwaway databases first: see
docs/deployment/database-migration.md.
"""

import argparse
import asyncio
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from f1_db.session import make_engine
from f1_db.storage import ObjectStore
from f1_worker.jobs.backup import PREFIX, BackupError, redact, run_pg_tool
from f1_worker.settings import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url

DB_DIR = Path(__file__).resolve().parents[3] / "packages" / "db-py"
TABLES = """select n.nspname, c.relname
            from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where c.relkind in ('r', 'p') and n.nspname !~ '^(pg_|information_schema)'"""


async def row_counts(url: str) -> dict[str, int]:
    engine = make_engine(url)
    try:
        async with engine.connect() as c:
            names = [(str(s), str(t)) for s, t in (await c.execute(text(TABLES))).all()]
            return {
                f"{s}.{t}": int(
                    await c.scalar(text(f'select count(*) from "{s}"."{t}"')) or 0  # noqa: S608
                )
                for s, t in names
            }
    finally:
        await engine.dispose()


def dump_counts(dump: Path) -> dict[str, int]:
    """Rows of each table in a dump, counted from its COPY blocks."""
    listing = subprocess.run(  # noqa: S603
        ["pg_restore", "--data-only", "--file=-", str(dump)],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    counts: dict[str, int] = {}
    table = None
    for line in listing.split("\n"):
        if table is None:
            if m := re.match(r'COPY (?:"?(\w+)"?)\."?(\w+)"? \(', line):
                table = f"{m[1]}.{m[2]}"
                counts[table] = 0
        elif line == "\\.":
            table = None
        else:
            counts[table] += 1
    return counts


def fetch_backup(key: str, to: Path) -> str:
    cfg = Config()
    if not cfg.s3_bucket:
        raise SystemExit("S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY and S3_BUCKET must be set")
    store = ObjectStore(
        cfg.s3_endpoint or None, cfg.s3_access_key, cfg.s3_secret_key, cfg.s3_bucket
    )
    if key == "newest":
        keys = [k for k in store.list_prefix(PREFIX) if k.endswith(".dump")]
        if not keys:
            raise SystemExit(f"No backups under {PREFIX}")
        key = max(keys)
    store.get_file(key, to)
    return key


def restore(dump: Path, target: str) -> None:
    argv = ["pg_restore", "--no-owner", "--no-privileges", str(dump)]
    try:
        run_pg_tool(argv, target, 3600)
    except BackupError as exc:
        # Two harmless complaints: PG < 17 doesn't know transaction_timeout, and `public` is
        # already there in a new database. Anything else is a failure.
        errors = [ln for ln in str(exc).splitlines() if "error:" in ln]
        harmless = ("transaction_timeout", 'schema "public" already exists')
        if not errors or any(not any(h in ln for h in harmless) for ln in errors):
            raise


def upgrade_schema(url: str) -> str | None:
    """Alembic to the newest version; what went wrong, if anything."""
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=DB_DIR,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )
    return redact(done.stderr[-1500:], make_url(url).password) if done.returncode else None


async def main(args: argparse.Namespace) -> int:
    target: str = args.target_url
    before = await row_counts(target)
    if before:
        print(f"The target already has {len(before)} tables. Use a new, empty database.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        dump = args.dump or Path(tmp) / "f1.dump"
        if args.source_url:
            print("Reading the old database (read only)")
            run_pg_tool(
                ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", f"--file={dump}"],
                args.source_url,
                3600,
            )
        elif args.backup:
            print("Using", fetch_backup(args.backup, dump))
        if args.keep:
            args.keep.write_bytes(dump.read_bytes())
            args.keep.chmod(0o600)
            print(f"Kept a copy at {args.keep}. It holds account data: store it privately.")
        expected = dump_counts(dump)
        restore(dump, target)
    counts = await row_counts(target)
    wrong = {t: (n, counts.get(t)) for t, n in expected.items() if counts.get(t) != n}
    for name in sorted(expected):
        print(f"{'WRONG' if name in wrong else 'ok   '} {name:<34} {counts.get(name)}")
    if wrong:
        print(f"{len(wrong)} table(s) differ from the dump")
        return 1
    if problem := upgrade_schema(target):
        print(problem)
        return 1
    print(f"Moved {sum(expected.values())} rows in {len(expected)} tables; the schema is current.")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--target-url", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-url")
    source.add_argument("--backup", nargs="?", const="newest", metavar="KEY")
    source.add_argument("--dump", type=Path)
    p.add_argument("--keep", type=Path, help="also save the dump here")
    sys.exit(asyncio.run(main(p.parse_args())))
