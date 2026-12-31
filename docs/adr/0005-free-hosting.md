# ADR 0005: Free hosting, with saved data as the safety net

Status: Accepted in code (2026-12-30), not yet deployed. Replaces ADR 0004.
Context: The Railway trial ran out and took api, worker, Postgres and Redis down. The site is a non-commercial portfolio project that must open on any day, at $0 a month.
Decision: Web and api are two Vercel Hobby projects from this repository. Postgres moves to Neon Free, next to the api. Cloudflare R2 stays for lap traces and backups. Scheduled GitHub Actions runs replace the always-on worker (`f1_worker.run_once`). Redis becomes optional. The web app carries saved answers of the public API and uses them, clearly marked, when the api can't answer.
Consequences: No live timing, updates hourly instead of every minute, rate limits per process, non-commercial use only. Migrations are run by hand before a merge. Both container images still build, so an always-on host (option B in `docs/deployment/free-architecture.md`) needs no code change. Options and sources: `docs/deployment/`.
