"""Restore drill: download the newest backup from object storage, pg_restore it into a scratch
database, run sanity checks and print a timing summary. See docs/runbooks/restore-drill.md.

    S3_ENDPOINT=... S3_ACCESS_KEY=... S3_SECRET_KEY=... S3_BUCKET=... \\
    uv run python apps/worker/scripts/restore_drill.py --target-url postgresql+asyncpg://... \\
        [--source-url postgresql+asyncpg://...] [--key backups/2026/12/13/f1-...dump]

Never point --target-url at production: --clean drops every object the dump contains.
"""

import argparse
import asyncio
import sys
import tempfile
import time
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from f1_db.session import make_engine
from f1_db.storage import ObjectStore
from f1_worker.jobs.backup import PREFIX, BackupError, run_pg_tool
from f1_worker.settings import Config
from sqlalchemy import text

DB_DIR = Path(__file__).resolve().parents[3] / "packages" / "db-py"
KEY_TABLES = [
    "seasons",
    "drivers",
    "teams",
    "races",
    "session_results",
    "driver_standings",
    "articles",
    "news_sources",
    "auth.user",
]


def alembic_head() -> str:
    cfg = AlembicConfig(str(DB_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(DB_DIR / "alembic"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    assert head is not None
    return head


async def inspect(url: str) -> tuple[str | None, bool, dict[str, int | None]]:
    """(alembic version, auth schema present, row counts; None = table missing)."""
    engine = make_engine(url)
    counts: dict[str, int | None] = {}
    async with engine.connect() as c:
        version = await c.scalar(text("select version_num from alembic_version"))
        has_auth = bool(await c.scalar(text("select 1 from pg_namespace where nspname = 'auth'")))
        for t in KEY_TABLES:
            exists = await c.scalar(text("select to_regclass(:t) is not null"), {"t": t})
            schema, _, name = t.rpartition(".")
            qualified = f'{schema or "public"}."{name}"'
            counts[t] = (
                await c.scalar(text(f"select count(*) from {qualified}"))  # noqa: S608 - fixed list
                if exists
                else None
            )
    await engine.dispose()
    return version, has_auth, counts


async def main(target_url: str, source_url: str | None, key: str | None) -> int:
    cfg = Config()
    if not cfg.s3_bucket:
        sys.exit("S3_BUCKET (and S3_ENDPOINT/S3_ACCESS_KEY/S3_SECRET_KEY) must be set")
    store = ObjectStore(
        cfg.s3_endpoint or None, cfg.s3_access_key, cfg.s3_secret_key, cfg.s3_bucket
    )
    keys = [k for k in store.list_prefix(PREFIX) if k.endswith(".dump")]
    if key is None:
        if not keys:
            sys.exit(f"no backups under {PREFIX} in bucket {cfg.s3_bucket}")
        key = keys[-1]  # keys sort by date and UTC timestamp
    timings: dict[str, float] = {}
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "restore.dump"
        t = time.monotonic()
        await asyncio.to_thread(store.get_file, key, dump)
        timings["download"] = time.monotonic() - t
        size = dump.stat().st_size
        t = time.monotonic()
        argv = ["pg_restore", "--no-owner", "--no-privileges", "--clean", "--if-exists"]
        try:
            await asyncio.to_thread(run_pg_tool, [*argv, str(dump)], target_url, 3600)
        except BackupError as exc:
            # pg_restore >= 17 always sends SET transaction_timeout, which a PG 16 server
            # rejects; pg_restore carries on, so that one error is harmless. Anything else fails.
            errors = [ln for ln in str(exc).splitlines() if "error:" in ln]
            if not errors or any("transaction_timeout" not in ln for ln in errors):
                raise
            print("warning  ignored SET transaction_timeout (pg_restore >= 17 into PG < 17)")
        timings["restore"] = time.monotonic() - t

    t = time.monotonic()
    head = alembic_head()
    version, has_auth, counts = await inspect(target_url)
    source = (await inspect(source_url))[2] if source_url else {}
    timings["checks"] = time.monotonic() - t

    failures = []
    if version != head:
        failures.append(f"alembic_version {version} != head {head}")
    if not has_auth:
        failures.append("auth schema missing")
    print(f"backup   {key} ({size / 1024:.1f} KiB)")
    print(f"alembic  {version} (head {head})")
    print(f"auth     {'present' if has_auth else 'MISSING'}")
    for t_name in KEY_TABLES:
        src = source.get(t_name)
        print(f"rows     {t_name:<16} {counts[t_name]}" + (f" (source {src})" if source else ""))
        if src and not counts[t_name]:
            failures.append(f"{t_name}: source has {src} rows, restored has {counts[t_name]}")
    print("timing   " + ", ".join(f"{k} {v:.2f}s" for k, v in timings.items()))
    for f in failures:
        print(f"FAIL     {f}")
    print("restore drill " + ("FAILED" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-url", required=True, help="scratch database (asyncpg URL)")
    parser.add_argument("--source-url", help="optional: compare row counts with this database")
    parser.add_argument("--key", help="restore this backup instead of the newest")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.target_url, args.source_url, args.key)))
