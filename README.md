# F1 Insight Hub

Unofficial F1 analytics platform. Not affiliated with Formula 1.

**Live: https://f1-insight-hub.vercel.app** · API: https://f1-insight-api.vercel.app · [what is in it and what isn't](docs/deployment/production-status.md)

- **3D lap replay**: two real laps against each other on the circuit's real shape, with ghost, corner analysis and telemetry
- **Garage**: the car in 3D, taken apart
- **Race predictions**: 10,000 simulated races for each Grand Prix, with the reasons
- **Strategy**: tyres and stops of every race, and a simulator
- Results, standings, news, and accounts with favourites and fantasy teams

2025 and 2026 are complete but for a few sessions; telemetry comes from [OpenF1](https://openf1.org), results from [Jolpica](https://github.com/jolpica/jolpica-f1).

## Quick start
    cp .env.example .env
    pnpm install && uv sync --all-packages
    make up
    set -a && . ./.env && set +a
    make migrate
    pnpm --filter @f1/web exec better-auth migrate --config src/lib/auth.ts -y
    uv run python apps/worker/scripts/seed_standings.py   # current season from Jolpica
    make api      # terminal 1
    make worker   # terminal 2
    make web      # terminal 3

Local S3-compatible storage is SeaweedFS (`s3` service, port 9000). Production uses Cloudflare R2.

Hosting costs nothing: web and api on Vercel, Postgres on Neon, files on Cloudflare R2, jobs in GitHub Actions (ADR 0005). When the
api can't be reached, the site shows saved data and says so. To set up your own, follow
[`docs/deployment/production-deployment.md`](docs/deployment/production-deployment.md).

The 3D garage, lap replay, prediction grid and strategy views are described in `docs/3d-experience/`:
`ARCHITECTURE.md` (how it works), `DATA_SOURCES.md` (what is real and what is drawn) and
`IMPLEMENTATION_PLAN.md` (status, test results, limits) and `performance-benchmark.md` (how to measure it on your own device). Model credits: `apps/web/public/models/CREDITS.md`.

See `docs/superpowers/specs` and `docs/superpowers/plans` for design and roadmap.

## Launch and operations
- Speed of the home page, and how it was measured: `docs/performance.md`
- Hosting (`docs/deployment/`): `production-status.md`, `production-deployment.md`, `data-recovery.md`, `scheduled-jobs.md`, `rollback.md`, `cost-monitoring.md`, `cpu-audit.md`, `stability-week.md`,
  `environment-variables.md`, `free-architecture.md`, `hosting-comparison.md`
- Launch gates: `docs/launch-checklist.md`
- Runbooks (`docs/runbooks/`): `cutover.md`, `rollback.md`, `incident-response.md`, `monitoring.md`,
  `restore-drill.md`, `notifications-setup.md`, plus feature runbooks (ingestion lag, live session,
  telemetry, fantasy scoring, model release).
