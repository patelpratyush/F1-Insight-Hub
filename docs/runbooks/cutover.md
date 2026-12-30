# Runbook: production cutover

> Written for Railway. For the free set-up see [production-deployment.md](../deployment/production-deployment.md). This still applies to an always-on host.

The owner runs these steps by hand; nothing here is automated. Tick the matching lines in
`docs/launch-checklist.md` as you go.

## 1. Freeze `legacy` (done 2026-12-17)
The old app's final commit is the tag `legacy-final`; the `legacy` branch was deleted. Every
commit is also in `main`'s history. To bring it back: `git branch legacy legacy-final`.

## 2. Staging soak (48 h)
There is no staging environment today (cost-free). If you set one up (a second Railway
environment plus a Vercel preview with its own env vars):
1. Deploy the release candidate there and set the repo variable `STAGING_URL` so the nightly
   ZAP baseline runs against it.
2. Add synthetic checks every few minutes (a free uptime checker): `GET /readyz`,
   `GET /v1/meta/freshness`, and the web home page.
3. Soak for 48 hours with zero 5xx alerts and zero worker crashes
   (`docs/runbooks/monitoring.md`).

Without staging, run the same checks against a Vercel preview pointed at production api, and
keep the production soak (step 3 checks every few hours for the first 48 h) instead.

## 3. Production deploy
Order matters, because migrations are forward-only:
1. **api**: merge to `main`; Railway builds the api and runs `alembic upgrade head` as the
   pre-deploy command, then waits for `/readyz`. If the migration fails, the old deployment
   keeps serving; fix forward.
2. **worker**: deploys from the same commit after the api is healthy (redeploy it manually in
   Railway if it raced ahead of the migration).
3. **web**: Vercel production deploy from `main`. Run Better Auth migrations first if the auth
   schema changed: `pnpm --filter @f1/web exec better-auth migrate --config src/lib/auth.ts -y`
   with production `AUTH_DATABASE_URL`.

## 4. Smoke checks
- `curl https://<api>/readyz` returns 200.
- `curl https://<api>/v1/meta/freshness`: every job has a recent `last_success_at`.
- Open one live replay (`/replay` or `/live/<past session>`) and watch it play.
- Sign up with a fresh account, sign out, sign in again; open Favorites and Settings.
- Footer links (Privacy, Terms, About) open.

## 5. Domain
1. Vercel > Project > Settings > Domains: add the domain and set the DNS records it shows.
2. Update `BETTER_AUTH_URL` (web), `AUTH_ISSUER`, `AUTH_JWKS_URL`, `CORS_ORIGINS` (api) and
   `WEB_BASE_URL` (worker) to the new domain, then redeploy each service.
3. Keep the old host as a permanent (301/308) redirect to the new domain for 90 days, then
   retire it.

## 6. After launch
Daily for the first week: review errors (Railway logs, Vercel Observability, Sentry if enabled)
and cost (Railway usage, Vercel usage, R2). If something breaks: `docs/runbooks/rollback.md` and
`docs/runbooks/incident-response.md`.
