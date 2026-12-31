# Runbook: telemetry (OpenF1 history to Parquet)

## How it runs

> With the free set-up there is no worker or queue: GitHub Actions runs `f1_worker.run_once`, which processes the three newest missing
> sessions each time. Use `--reprocess` instead of `backfill_telemetry.py` ([scheduled-jobs.md](../deployment/scheduled-jobs.md#by-hand)), and give the API a
> read-only R2 token.

- Source: OpenF1's free historical API, 2023 onwards (`apps/worker/src/f1_worker/sources/openf1_telemetry.py`).
  One session costs about 4 + 2 × drivers requests, paced 2.1 s apart for the free tier's
  30 requests/min: roughly 2.5 minutes per session.
- `telemetry_task` (worker) resamples every valid lap to 500 points and writes
  `telemetry/{year}/{round}/{type}/{driver_ref}/{lap}.v3.parquet` (zstd, ~30 KB per lap: a race of
  ~1,000 valid laps is ~30 MB, qualifying ~8 MB, a season ~1 GB) to object storage, then the `telemetry_index` rows, then marks
  `telemetry_status` `ready`. Index rows are committed only after every file is written.
- `v2` files add elevation (`z`); without it the 3D circuit is drawn flat and says so. `v3` files credit each lap to the driver who had
  that car number in that session. Older 2025 files can name the wrong driver: reprocess them once.
- The scheduler enqueues it 45 minutes after a session finishes. A nightly cron (04:30 UTC)
  enqueues the 3 most recent finished 2023+ sessions that were never processed. Failed sessions
  are not retried automatically (a permanent failure would hold a slot forever).
- The api serves `/v1/telemetry/...`; finished-session responses are immutable (strong ETag,
  one-year cache). It keeps decoded laps (256) and rendered compare bodies (512, ~50 KB each,
  so ~25 MB) in memory per process.

## Enable telemetry in production (Cloudflare R2 free tier)

Telemetry is off until a bucket is configured; the pages then say "Telemetry isn't enabled yet".
The R2 free tier (10 GB storage, no egress fees) holds 2023 to 2026 (~4 GB) with room to spare;
reads are well inside its free 10 million per month because the api caches decoded laps.

1. In Cloudflare: R2 → create bucket `f1-telemetry` (location: automatic). Creating the
   account and enabling R2 needs a payment method on file, even on the free tier.
2. R2 → Manage API tokens → create a token with **Object Read & Write** scoped to that bucket.
   Note the access key id, secret, and the S3 endpoint
   `https://<account id>.r2.cloudflarestorage.com`.
3. Set the same four variables on **both** Railway services (API and Worker):
   `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET=f1-telemetry`.
   Never commit them; `.env` stays untracked.
4. Redeploy both services (a variable change alone doesn't redeploy on Railway), then check:
   `GET /v1/telemetry/{season}/{round}/R/laps` returns 202 (pending) instead of 503.
5. Backfill (below). Watch the R2 dashboard's storage figure stay well under 10 GB.

## Backfill past sessions

    DATABASE_URL=... REDIS_URL=... uv run python apps/worker/scripts/backfill_telemetry.py --season 2025 --rounds 1-24

- Enqueues every finished R/Q/SPRINT/SQ session in those rounds, 3 minutes apart (jobs run in
  parallel otherwise and would trip OpenF1's rate limit). A full season is about 60 sessions,
  about 3 hours.
- Safe to re-run: `ready` and `processing` sessions are skipped, and job ids
  (`telemetry:<session id>`) dedupe anything still queued.
- Point `DATABASE_URL`/`REDIS_URL` at production (e.g. `railway run --service Worker ...`).

## Reprocess one session

    ... backfill_telemetry.py --season 2025 --rounds 3 --force

`--force` deletes that round's index and status rows. Stored objects are immutable: a file that
already exists under the current name is reused, not rewritten. A fix that changes what the files
hold therefore needs a new `KEY_SUFFIX` in `jobs/telemetry.py` (as the right drivers did with `v3`); the api
reads old and new files alike. Use `--force` after such a change, or to retry a `failed` session. The api caches
rendered compare bodies per process: redeploy (or restart) the API afterwards so no stale
compare is served.

## When a session fails

`telemetry_status.error` holds the first 500 characters of the error; the laps endpoint returns
it as a 404 problem. Common causes:

- `Telemetry unavailable before 2023`: expected; nothing to do.
- `Session not found in OpenF1`: OpenF1 has no matching session (name/date). Check
  `https://api.openf1.org/v1/sessions?year=<year>`; retry later with `--force`.
- HTTP 429 after retries: another job overlapped. Re-run with `--force` for that round.
- OpenF1 changed a field name: the loader reads `laps` (`lap_duration`, `date_start`,
  `duration_sector_1..3`, `is_pit_out_lap`), `car_data` (`speed`, `throttle`, `brake`,
  `n_gear`, `rpm`, `date`), `location` (`x`, `y`, `date`), `pit`, `stints` and
  `race_control` (`message`). Missing numeric fields are read as 0, so a rename shows up as flat
  traces, not a crash: compare a fresh lap against an older one, update
  `openf1_telemetry.py` and its tests, then reprocess with `--force`.

## Capacity check

    uv run python apps/api/tests/load/telemetry_compare.py

Needs a seeded database and bucket (`seed_browse.py`, as in CI). It seeds 40 laps into 2025
round 1 qualifying, starts the api in its own process and fires 200 requests with 50 in flight.
Budget: p95 under 300 ms cold and 150 ms cached, every lap file read once. Results depend on the
machine: run it on a quiet machine or CI runner.
