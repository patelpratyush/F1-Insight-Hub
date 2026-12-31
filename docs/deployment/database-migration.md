# Moving the database

Tested 2026-12-30 with throwaway local databases: 46 tables and 7,807 rows arrived with equal counts. It has **not** been run
on production data. Do [data-recovery.md](data-recovery.md) step 1 first.

## What you need on your computer

- The repository on this branch, with `uv sync --all-packages` done.
- `pg_dump` and `pg_restore` 18 or newer: `brew install postgresql@18`, then
  `export PATH="$(brew --prefix postgresql@18)/bin:$PATH"`. Check with `pg_restore --version`.
- The new database's **direct** connection string. On Neon, turn off "Connection pooling" in the Connect dialog; the host must
  not contain `-pooler`.

## The move

Put the secrets in the shell, not in a file. Start the lines with a space so the shell doesn't remember them.

```bash
 export NEW_DB='postgresql://…?sslmode=require'     # Neon, direct
 export S3_ENDPOINT='https://<account id>.r2.cloudflarestorage.com' S3_BUCKET=f1-telemetry
 export S3_ACCESS_KEY='…' S3_SECRET_KEY='…'         # R2 token with read access

# from the newest backup in R2 (usual case), keeping a copy
uv run python apps/worker/scripts/move_database.py --target-url "$NEW_DB" --backup --keep ~/f1-last-railway.dump
```

Other sources: `--backup backups/2026/12/19/f1-….dump` for a particular one, `--dump ./f1.dump` for a file,
`--source-url "$OLD_DB"` for a running database, which is only read.

The script:

1. refuses a target that already has tables (it never drops or overwrites anything);
2. restores the app tables and the `auth` schema;
3. counts the rows of every table against the source, and exits with an error if any differ;
4. brings the schema up to date with Alembic.

### Starting empty

Only if there is no backup at all:

```bash
DATABASE_URL="$NEW_DB" uv run --directory packages/db-py alembic upgrade head
AUTH_DATABASE_URL="$NEW_DB&options=-c%20search_path%3Dauth" \
  pnpm --filter @f1/web exec better-auth migrate --config src/lib/auth.ts -y      # needs .env loaded for the other variables
export DATABASE_URL="$NEW_DB" REDIS_URL=off
uv run python -m f1_worker.run_once --reprocess season --season 2025      # about 4 minutes each, oldest first
uv run python -m f1_worker.run_once --reprocess season --season 2026
uv run python -m f1_worker.run_once --reprocess laps --season 2025 --max-minutes 60
uv run python -m f1_worker.run_once --reprocess laps --season 2026 --max-minutes 60
uv run python -m f1_worker.run_once                                       # news, weather, what is due now
```

Ratings start from what is in the database: add 2023 and 2024 first if you want predictions closer to the original ones. Every
command can be run again; it carries on where it stopped.

## Check it

```bash
DATABASE_URL="$NEW_DB" uv run --directory packages/db-py alembic current           # ends with (head)
DATABASE_URL="$NEW_DB" uv run python -m f1_worker.run_once --dry-run               # lists what is due, changes nothing
```

**Keep the same `BETTER_AUTH_SECRET`.** The sign-in keys in the database are encrypted with it. With a new secret nobody can
sign in until the keys are made again.

## Going back

The old database is never touched, so going back is setting `DATABASE_URL` and `AUTH_DATABASE_URL` to the old values and
redeploying. Things written to the new database in the meantime aren't in the old one. To try the move again, delete the new
Neon branch or project and create another.

## How the code connects

| Need | How |
|---|---|
| Any provider's string | `DATABASE_URL` takes `postgres://`, `postgresql://` or `postgresql+asyncpg://` |
| Encryption | `?sslmode=require`; `verify-full` also checks the certificate |
| Pooling | A Neon `-pooler` host or Supabase port 6543 is recognised, and prepared statements are turned off. Use the pooled address for the API only |
| Few connections | `DB_POOL_SIZE=2` for each API process; at most 3 for each web instance |
| A sleeping database | Three attempts with growing pauses. A wrong password isn't retried |
| Limits | 10 s to connect, 60 s for a query |
| Repeated or late jobs | Every write is an upsert on a natural key, so running twice changes nothing |
| One run at a time | A lease in `ingestion_runs`, which expires by itself |

`AUTH_DATABASE_URL` must be the **direct** address: it sets the `auth` search path, which
[a pooled connection doesn't keep](https://neon.com/docs/connect/connection-pooling).

## What is kept, and for how long

| Data | Kept |
|---|---|
| Results, laps, predictions, fantasy | For good. Two seasons take about 29 MB of Neon's 1 GB |
| Lap traces | For good, in R2 |
| Backups | 30 days, daily |
| Deleted accounts | Removed at once; a daily job clears anything left over |

Schema changes stay in Alembic (`packages/db-py`), forward only.
