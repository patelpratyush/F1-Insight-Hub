# Scheduled jobs

GitHub Actions starts `f1_worker.run_once`, which works out what is due from the database, does it and stops. Late, missed and
repeated starts are all harmless. Workflow: `.github/workflows/scheduled-jobs.yml`. It costs nothing in a public repository.

**It is on** since 2026-12-31. It runs only while the repository variable `SCHEDULED_JOBS` is `on`, and only from `main`.

## Turning it on

1. Settings > Environments > New environment > `production-data`. Under "Deployment branches", allow only `main`.
2. Add the secrets and variables listed in [environment-variables.md](environment-variables.md#data-jobs-github).
3. Settings > Secrets and variables > Actions > **Variables** > New repository variable: `SCHEDULED_JOBS` = `on`.
4. Actions > scheduled-jobs > Run workflow, with **"Only say what is due"** ticked. It changes no data; the page shows what would run.
5. Run it again unticked.

To stop: delete the variable. Nothing else needs changing.

## When it runs

| Start (UTC) | |
|---|---|
| Every hour at :23 | What is due |
| Also at :53, Friday to Monday | Race weekends |

GitHub starts many of them hours late or not at all: 2 of about 15 in the first night. So nothing depends on a certain start.
A timer at Cloudflare can start them on time, once you set it up: [reliable-schedule.md](reliable-schedule.md).

## What it does

| Job | When it is due | Source |
|---|---|---|
| backup | Any scheduled run, 22 h since the last | `pg_dump` to R2, kept 30 days |
| calendar, entry_list | Once a day | Jolpica |
| sessions | Every run: marks sessions as finished | Database |
| results | A finished race still without results, then daily for two weeks: penalties can change them | Jolpica |
| standings, constructors | Hourly for 4 days after a race, else daily | Jolpica |
| weather | Every 5 h when a race is near | Open-Meteo |
| predictions | Race week, after final practice, after qualifying | The model |
| fantasy | Every run: locks teams, scores races | Database |
| news | Every run | Four news feeds |
| notifications | If email or push is set up | Resend, web push |
| account_purge | Daily, clears leftovers of deleted accounts | Database |
| laps | A recent session without tyre stints | OpenF1 |
| telemetry | Sessions without lap traces, newest first, then ones cut off over 3 hours ago, with their tyres and stops. About a minute each | OpenF1 to R2 |

They follow **the current year**. A past season has to be asked for (below). An empty bucket fills itself, three sessions a run.

## By hand

Actions > scheduled-jobs > Run workflow, or from your computer with `DATABASE_URL`, the `S3_*` variables and `REDIS_URL=off` set:

| Wish | Workflow fields | Command: `uv run python -m f1_worker.run_once …` |
|---|---|---|
| What is due? | tick "Only say what is due" | `--dry-run` |
| Certain jobs, due or not | Jobs: `standings,results` | `--only standings,results` |
| A whole past season: calendar, results, standings, predictions | `season`, 2025 | `--reprocess season --season 2025` |
| Its laps, tyres and stops | `laps`, 2025 | `--reprocess laps --season 2025` |
| Results of certain rounds again, for penalties that came more than two weeks later | `results`, 2026, rounds `6,9` | `--reprocess results --season 2026 --rounds 6,9` |
| Lap traces of certain rounds first | `missing`, 2026, rounds `6,23` | `--reprocess missing --season 2026 --rounds 6,23` |
| Sessions that failed | `failed`, 2026 | `--reprocess failed --season 2026` |
| Files from older code | `outdated`, 2025 | `--reprocess outdated --season 2025` |

`--max-minutes` (5 to 110 in the workflow, 25 if left alone) stops it starting new work after that long. The rest waits for the next run.

## When a session has no laps

`telemetry_status` says why, and so do `/telemetry` and `/replay`:

| Status | Meaning | Tried again |
|---|---|---|
| `pending`, `processing` | Its turn hasn't come, or it is being worked on | Next run; after 3 hours if cut off |
| `waiting` | OpenF1 can't be reached, or hasn't published all of it yet | After 3 hours |
| `missing` | More than a week old, and OpenF1 gave the same incomplete answer twice, over 3 hours apart | Once a month, until a year after the session |
| `failed` | A mistake on our side. The reason is in the `error` column | Only by hand: `failed` |
| `ready` | Its laps can be opened | |

A run doesn't fail over sessions that OpenF1 hasn't got: the summary lists them as "not available". It does fail on anything
else, and when three or more are missing and none worked, as then OpenF1 has probably changed.

Known: Azerbaijan 2025, qualifying. OpenF1 has its tyres and car data but no laps.

## Repairing 2025

Once, after the database move. Older code credited 2025 laps by the numbers drivers use now, so Verstappen's went to Norris.

1. Run workflow: reprocess `outdated`, season `2025`, max minutes `110`.
2. Repeat until the page says "0 session(s) to reprocess". About a minute a session: 2025 has 60, so one run
   may do. The old files stay readable meanwhile.
3. Do the same for 2026 if you want hills in its 3D circuits.
4. Check: `/telemetry/2025/3/Q` lists Verstappen with his own laps. Redeploy the API to empty its caches.

## If something goes wrong

- **Each run has a summary page**: what ran, what failed, and when each kind of data was last updated. A failed job makes the run red, and
  GitHub emails you.
- A failed job is tried three times in the run, and again in the next. Mistakes in the data aren't retried, only passing trouble.
- One job failing doesn't stop the others.
- "Another run is still going": the earlier one holds a lease in `ingestion_runs`, which expires by itself.
- GitHub [switches schedules off after 60 days without activity in the repository](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
  Turn it on again: Actions > scheduled-jobs > Enable workflow. Until then the site shows its last data with the date.

## Safety

- The logs are **public**, like the repository. The runner prints counts and job names only, and removes passwords from errors.
- The secrets live in an environment that only `main` can use. Pull requests, forks included, can't reach them.
- The workflow can read the repository, nothing more.
- Outside limits are kept: OpenF1 30 requests a minute, Jolpica 4 a second and 500 an hour.
