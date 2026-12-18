# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Stack
Polyglot monorepo: pnpm + Turborepo (TS, Node >= 22) and a uv workspace (Python >= 3.12).
- `apps/web` Next.js 16 + Better Auth · `apps/api` FastAPI · `apps/worker` Arq jobs
- `packages/core-py` pure domain logic · `packages/db-py` SQLAlchemy + Alembic migrations · `packages/contract` generated TS API client · `packages/ui` shared components

## Local setup
```bash
cp .env.example .env
pnpm install && uv sync --all-packages
make up                       # postgres, redis, SeaweedFS (local S3)
set -a && . ./.env && set +a  # .env is NOT auto-loaded; source it in each shell
make migrate
pnpm --filter @f1/web exec better-auth migrate --config src/lib/auth.ts -y
make api / make worker / make web   # separate terminals
```

## Checks (what CI runs)
```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy packages apps                                   # strict
uv run pytest --cov=f1_core --cov-fail-under=90 packages/core-py
uv run pytest apps packages/db-py                           # needs Docker running (testcontainers)
pnpm lint && pnpm typecheck && pnpm test
```
Single tests: `uv run pytest path/test_x.py::test_name` · `pnpm --filter @f1/web exec vitest run path/to/file.test.tsx` · E2E needs `next build` first: `pnpm --filter @f1/web e2e -- e2e/foo.spec.ts`.
`/verify` runs all of the above.

## Rules and gotchas
- **API contract:** any change to API request/response schemas → run `pnpm contract` and commit the regenerated `packages/contract/src/schema.d.ts` in the same change. CI fails on drift.
- `packages/core-py` must stay pure (no I/O) and keep >= 90% coverage.
- New migrations go in `packages/db-py` (Alembic). Prod runs `alembic upgrade head` on api deploy.
- Turbo strict env mode: a new env var used at web build time must be added to `turbo.json` `build.env`, or it is silently undefined.
- TS uses `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`: index access is `T | undefined`, and optional props can't be assigned `undefined` explicitly.
- Next 16: request interception lives in `apps/web/src/proxy.ts` (not `middleware.ts`).
- Auth: Better Auth (web) issues JWTs in its own `auth` schema; the api only verifies them via JWKS and never handles passwords.
- Ruff enables bandit (`S`) rules; only `S101` is ignored.
- `packages/ui` and `packages/contract` have no ESLint; their `lint` is `tsc --noEmit`.
- Deploy: api/worker/Postgres/Redis on Railway, web on Vercel. `infra/terraform` is stale (ADR 0004); don't update it.
- Architecture decisions: `docs/adr/`. Phase specs/plans: `docs/superpowers/`.

## Git
Feature branch → PR to `main`; CI is the merge gate. Conventional Commits with scope, e.g. `feat(web):`, `fix(api):`, `test(telemetry):`.
