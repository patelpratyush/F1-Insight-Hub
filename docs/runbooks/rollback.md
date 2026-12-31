# Runbook: rollback

> Written for Railway. For the free set-up see [rollback.md](../deployment/rollback.md). This still applies to an always-on host.

Roll back when a deploy causes errors you cannot fix forward within about 15 minutes.

## Rules
- **Migrations are forward-only.** There are no down-migrations in production. A rollback
  target must work with the *current* schema.
- That is why schema changes follow expand-then-contract: first add new columns/tables
  (nullable or with defaults) and ship code that works with both shapes; remove old columns
  only in a later release, once no running code uses them. Then the previous deployment is
  always schema-compatible.
- If a release contains a contract step (drop/rename), it cannot be rolled back across: fix
  forward instead.

## api and worker (Railway)
1. Railway > service > Deployments: pick the last good deployment > **Redeploy** (or
   **Rollback**). Do the api first, then the worker if it changed in the same release.
2. The pre-deploy `alembic upgrade head` is a no-op when the schema is already at head.
3. Check `/readyz` and the monitors (`docs/runbooks/monitoring.md`).

## web (Vercel)
1. Vercel > Project > Deployments: open the last good production deployment >
   **Instant Rollback** (or `vercel rollback <deployment-url>`).
2. Instant rollback does not change env vars: if the bad release needed a new variable, the
   old deployment ignores it.
3. After an instant rollback Vercel stops promoting new production deploys automatically.
   Merge the fix (or a revert) to `main`, then promote that deployment (Deployments >
   Promote, or `vercel promote <deployment-url>`).

## Afterwards
Revert or fix the offending commit on `main` through a PR, and write a short note in the
incident log (`docs/runbooks/incident-response.md`).
