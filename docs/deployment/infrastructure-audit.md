# Infrastructure audit

> How it was **before** the move of 2026-12-31. Now: [production-status.md](production-status.md).

Checked 2026-12-30, from outside and read-only. Next: [hosting-comparison.md](hosting-comparison.md), [free-architecture.md](free-architecture.md).

## What production looks like today

| | State |
|---|---|
| Web (Vercel Hobby) | Up, running the code on `main`. Pages that need the API say it is unavailable |
| API, worker, Postgres, Redis (Railway) | **Down.** The API address answers `404 Application not found`. The last deployment was 2026-12-20 |
| Telemetry files and backups (Cloudflare R2, bucket `f1-telemetry`) | Outside Railway, so not affected by its trial ending. Not checked from here: that needs a key |

What that means for the data: [data-recovery.md](data-recovery.md).

## Every service

CPU and memory were measured with the production images and the full 2025 and 2026 seasons unless marked "estimate".

| Service | What for | Needs | Must it always run? | Can saved data replace it? | Free alternative |
|---|---|---|---|---|---|
| **Next.js web** | Pages, sign-in, 3D views | Node 22, serverless | No | It carries the saved data itself | Already free on Vercel Hobby |
| **FastAPI** | Reads data, runs strategy and what-if simulations, private data | Python 3.12+. 99 MB idle, 217 MB peak on import. Starts in 1.7 s. Bursts of CPU for a simulation | No, only during a request | For the reads and the strategy model, yes. Not for accounts or new what-if runs | Vercel Python functions |
| **Worker** | Fetches results, telemetry, news; predictions; backups | Python 3.12+, `pg_dump` 18 for backups. Up to about an hour after a race weekend, usually under a minute | No. Only live timing needed it | No | GitHub Actions on a schedule |
| **Postgres** | Everything except lap traces | 29 MB with two seasons (local copy); the last production dump was 1.4 MB compressed | No, it may sleep between requests | For public data, yes | Neon |
| **Redis** | Response cache, rate limits, live timing stream, job queue | Under 25 MB (estimate) | Only for live timing | Yes, by memory in each API process | None needed; Upstash if wanted |
| **Object storage** | One Parquet file per lap (about 30 KB) and database backups | About 1 GB a season, S3-compatible | It is storage | Three sessions are saved with the site | Cloudflare R2, as now |
| **Accounts (Better Auth)** | Sign-in, inside the web app | Its own `auth` schema in the same Postgres | No | **Never**: private | Same as Postgres |

Outside sources: Jolpica (results), OpenF1 (telemetry), Open-Meteo (weather), four news feeds. None needs a key. Optional,
all off by default: Resend (email), web push, Sentry, the Claude API.

The prediction engine (10,000 simulated races) runs in the worker and stores its result. The strategy engine runs in the API
in well under a second, and in the browser when the API can't be reached.

## What depended on Railway

| Dependency | Now |
|---|---|
| Hosting of api, worker, Postgres, Redis | Any host: containers still build, and the API also runs on Vercel |
| Pre-deploy command `alembic upgrade head` | Run by hand before merging a change with a migration ([production-deployment.md](production-deployment.md)) |
| The always-on worker's own timers | `f1_worker.run_once`, started by GitHub Actions ([scheduled-jobs.md](scheduled-jobs.md)) |
| Redis being there | Optional: `REDIS_URL=off` keeps caches and limits in the process |
| `X-Forwarded-For` with two entries | `TRUSTED_PROXY_HOPS` (2 on Railway, 1 on Vercel) |

Railway still works with this code. `infra/terraform` is out of date and not used.

## Configuration in the repository

| File | For |
|---|---|
| `apps/api/vercel.json`, `apps/api/app.py` | The API as a Vercel project |
| `infra/docker/{api,worker}.Dockerfile` | The same programs as containers, for any other host. Both were built and run on 2026-12-30 |
| `.github/workflows/scheduled-jobs.yml` | Data jobs. **Off** until you switch it on |
| `.github/workflows/{ci,nightly}.yml` | Checks. They need no production access |
| `.env.example` | Every variable, with safe local values |
