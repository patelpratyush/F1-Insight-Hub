# Runbook: database backups and restore drill

**Launch gate:** a successful restore drill of a production backup within the previous 7 days.
Record each drill in the log at the bottom.

## How backups run

> With the free set-up the first scheduled GitHub Actions run after 22 hours makes the backup ([scheduled-jobs.md](../deployment/scheduled-jobs.md)). Restore into a new
> database with `apps/worker/scripts/move_database.py --backup`, which also compares row counts.

- `backup_task` (worker, `apps/worker/src/f1_worker/jobs/backup.py`) runs daily at 02:15 UTC:
  `pg_dump --format=custom --no-owner --no-privileges` of the whole app database, including the
  `auth` schema (Better Auth users, sessions, JWKS), uploaded to
  `backups/YYYY/MM/DD/f1-<UTC timestamp>.dump` in the object storage bucket (R2 `f1-telemetry`
  in production). It then deletes `backups/` objects whose key date is more than 30 days old,
  except those from before 2027: the originals from Railway, which exist nowhere else (`ARCHIVE_BEFORE`).
  Nothing outside `backups/` is touched.
- Off by default. It runs only when the worker has the S3 settings (`S3_BUCKET` etc., the same
  ones telemetry uses) **and** `BACKUP_ENABLED=true`; otherwise it logs `backup_disabled`.
- The worker image ships `pg_dump` 18 from the PGDG apt repo (`infra/docker/worker.Dockerfile`).
  pg_dump refuses servers newer than itself, so bump the client when Postgres moves past 18.
- The password goes to `pg_dump` through `PGPASSWORD`, never argv; errors are redacted.
- Size: ~115 KiB for the seeded dev data. 30 dailies of a production-sized dump stay far inside
  the R2 free tier (10 GB) unless the database grows past ~300 MB compressed.

## Enable in production

1. Telemetry's R2 variables must already be set on the Worker service (see `telemetry.md`).
2. Railway → Worker → Variables: `BACKUP_ENABLED=true`. Redeploy.
3. After the next 02:15 UTC run, check the worker logs for `backup_uploaded key=backups/... size_bytes=...` and the object in R2.

## The originals from 2026

`backups/2026/` is the only copy of the data from the time on Railway. Three layers, each enough by itself:

1. **The code never deletes them** (`ARCHIVE_BEFORE` in `backup.py`, tested). This is what matters before 2027-01-13, when the
   30 days of the first ones are over.
2. **A lock in Cloudflare**, free, against a mistake or a stolen key: R2 > `f1-telemetry` > Settings > **Bucket lock rules** > Add
   rule, name `originals-2026`, prefix `backups/2026/`, **Indefinite**.
   [Nobody can then delete or overwrite them](https://developers.cloudflare.com/r2/buckets/bucket-locks/) until the rule is removed.
   Only after layer 1 is live: with the lock alone every daily backup would try to delete them and be marked as failed.
3. **A copy somewhere else**, against losing the Cloudflare account: R2 > `f1-telemetry` > `backups/2026/12/` > open the newest
   file before December 20 > Download. It holds email addresses and password hashes, so keep it private.

New backups keep the 30 days. Space: about 6 MB for each file.

## The quick way: on GitHub

Actions > restore-drill > Run workflow, on `main`. `apps/worker/scripts/verify_backup.py` takes the newest backup from R2, restores it into an empty Postgres 18
on GitHub's machine and throws that away afterwards. The run is green only if:

- every table holds as many rows as the backup file lists for it, and every foreign key holds
- tables, columns, constraints and indexes are the same as in production, and the schema version is that of the code
- no table is empty that has rows in production

Then it says for each table whether its rows are the same as in production now, or changed since the backup, which is normal for busy ones.

**What it can touch:** it lists and downloads backups, and asks production in transactions that Postgres refuses writes in. It never writes to either.
**What the public log shows:** fixed phrases, table names and the backup's name. No rows, no numbers of rows, no error text.

It uses the credentials of the jobs. To give it ones that can't write at all, add these secrets to the environment `production-data`; it then uses them by itself:

| Secret | How to get it |
|---|---|
| `READONLY_S3_ACCESS_KEY`, `READONLY_S3_SECRET_KEY` | Cloudflare > R2 > Manage API tokens: **Object Read only**, bucket `f1-telemetry`. The API already has such a token |
| `READONLY_DATABASE_URL` | In Neon's SQL editor: `create role drill login password '…'; grant usage on schema public, auth to drill; grant select on all tables in schema public, auth to drill;` then the direct address with that name and password. Grant again after a migration that adds a table |

The way below does the same on your own computer.

## Restore drill against production (repeat at least every 7 days before launch)

Never restore into the production database: `--clean` drops every object the dump contains.

1. Start a scratch Postgres of the **same major version as production**, e.g.
   `docker run -d --name restore-scratch -e POSTGRES_USER=f1 -e POSTGRES_PASSWORD=f1 -e POSTGRES_DB=f1 -p 5474:5432 postgres:18-alpine`
   (production runs Postgres 18; match the tag to `select version()` on Railway).
2. Have `pg_restore` >= the version that made the dump (18): `brew install postgresql@18`, or
   run it from `postgres:18-alpine` with `--network host`.
3. Export R2 read credentials (an R2 token with Object Read on `f1-telemetry` is enough):
   ```bash
   export S3_ENDPOINT=https://<account id>.r2.cloudflarestorage.com
   export S3_ACCESS_KEY=... S3_SECRET_KEY=... S3_BUCKET=f1-telemetry
   ```
4. Run the drill (downloads the newest `backups/...dump`, restores, checks):
   ```bash
   uv run python apps/worker/scripts/restore_drill.py \
     --target-url postgresql+asyncpg://f1:f1@localhost:5474/f1
   ```
   Add `--source-url <prod DATABASE_URL>` to compare row counts with production (read-only
   queries), and `--key backups/...dump` to restore a specific backup. The script fails (exit 1)
   unless `alembic_version` equals the repo's head, the `auth` schema exists, and every key table
   that has rows in the source has rows after the restore. Check out the commit that is deployed
   so "head" matches production.
5. Smoke the restored database through the api (uvicorn in a second terminal):
   ```bash
   DATABASE_URL=postgresql+asyncpg://f1:f1@localhost:5474/f1 uv run --directory packages/db-py alembic current
   DATABASE_URL=postgresql+asyncpg://f1:f1@localhost:5474/f1 uv run uvicorn f1_api.main:create_app --factory --port 8074
   curl localhost:8074/v1/standings/drivers?season=2025; curl localhost:8074/v1/news; curl localhost:8074/v1/meta/freshness
   ```
6. Record the drill below (date, backup key, size, download/restore durations, result), then
   `docker rm -f restore-scratch` and delete any local copy of the dump (it holds user emails and
   password hashes).

Known noise: `pg_restore` 17+ always sends `SET transaction_timeout = 0`, which a PG 16 server
rejects. pg_restore continues past it; the drill script tolerates exactly that one error and
prints a warning. Any other restore error fails the drill.

## Drill log

| Date (UTC) | Environment | Backup | Size | Backup | Download | Restore | Checks | Result |
|---|---|---|---|---|---|---|---|---|
| 2026-12-14 | local (seeded dev data) | `backups/2026/12/14/f1-20261214T000238Z.dump` | 117,462 B | 0.88 s | 0.05 s | 1.99 s | 0.33 s | OK |
| 2026-12-17 | **production backup**, local scratch target | `backups/2026/12/17/f1-20261217T021500Z.dump` | 1354.6 KiB | scheduled 02:15 run | 0.76 s | 1.28 s | 1.89 s | OK |
| 2026-12-31 | **production backup**, restore-drill workflow | `backups/2026/12/31/f1-20261231T190011Z.dump` | 5.7 MB | by hand, 9 s | | | | OK: all 46 tables, schema as in production |

### 2026-12-17 production drill details

- Newest scheduled backup from R2 into an empty `postgres:18-alpine` (production is 18.7), bound
  to localhost and removed afterwards; row counts compared read-only with production.
- Schema `0008_p5_account` = repo head; `auth` schema present. Counts equal production for
  seasons, drivers, teams, races, session_results, driver_standings, news_sources and auth.user;
  articles 226 of 256 (30 arrived after the backup).
- Api on the restored database: standings, calendar, news and freshness returned 200.
- Satisfies the launch gate until 2026-12-24; repeat it if launch is later.

### 2026-12-14 local drill details

- Source and target: `postgres:16-alpine` (16.16) on ports 5473/5474; object storage SeaweedFS
  4.53 on 9073 (bucket `f1-telemetry`). Tools: host `pg_dump`/`pg_restore` 18.6 (Homebrew);
  the worker image has 18.7 (PGDG, Debian trixie).
- Source: `alembic upgrade head`, the standings/browse/news seed scripts, Better Auth tables
  (`better-auth migrate`) and 2 test users inserted into `auth."user"`.
- Backup: `backup_task` with `BACKUP_ENABLED=true` and the local S3 settings (pg_dump + upload).
- Restore: `restore_drill.py --source-url` into the empty target. One ignored
  `transaction_timeout` error (PG 16 target), as above.
- Restored row counts (equal to source): seasons 1, drivers 3, teams 2, races 2,
  session_results 3, driver_standings 2, articles 4, news_sources 6, auth.user 2.
- `alembic current` on the target: `0007_p5_notifications (head)`. Api (uvicorn on the target):
  `/v1/standings/drivers`, `/v1/standings/constructors`, `/v1/calendar`, `/v1/news`,
  `/v1/meta/freshness` returned 200 with the seeded data; `/readyz` reported postgres ok (redis
  was not running for the drill).
- This was not a production drill: it does not satisfy the launch gate.
