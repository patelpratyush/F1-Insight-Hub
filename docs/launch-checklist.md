# Launch checklist

> Written for the first launch on Railway and kept for reference. What counts now: [production-status.md](deployment/production-status.md) and [final-audit.md](final-audit.md).

> Going live on the free set-up: follow [production-deployment.md](deployment/production-deployment.md). The Railway lines below then don't apply.

Every gate must be ticked before the production cutover. The owner executes and ticks each
line; write the date and evidence (link, command output) next to it.

## Quality gates
- [x] CI green on `main` (all jobs). 2026-12-17.
- [ ] Load tests pass against the target environment (`infra/k6`): `read_heavy` p95 < 200 ms, `live_sse`, `write_mix`. **Open:** `read_heavy` p95 was 1.3 s (median 46 ms, no errors) on a laptop with the cache on; not measured on Railway.
- [ ] OWASP ZAP baseline clean, no high findings (nightly job; needs the `STAGING_URL` repo variable).
- [x] axe clean (`apps/web/e2e/a11y.spec.ts`, includes `/privacy`, `/terms`, `/about`). Runs in CI e2e.
- [ ] Open items in `docs/security-review.md` resolved or accepted. Web CSP `'unsafe-inline'` scripts accepted 2026-12-17; left: the ZAP scan (row 12), which needs a `STAGING_URL`.

## Data safety
- [x] Backups enabled (daily since 2026-12-14): `BACKUP_ENABLED=true` plus `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` on the worker; a dump appears under `backups/` in R2.
- [x] Restore drill done within the last 7 days and recorded in `docs/runbooks/restore-drill.md`. 2026-12-17, production backup; valid until 2026-12-24.

## Operations
- [ ] Monitoring set up as in `docs/runbooks/monitoring.md` (Railway monitors, Vercel notifications, manual checks scheduled).
- [ ] Runbooks read: `cutover.md`, `rollback.md`, `incident-response.md`, `notifications-setup.md`.
- [ ] Secrets set (names only; values live in Railway/Vercel):
  - web (Vercel): `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, `AUTH_DATABASE_URL`, `API_BASE_URL`, `ADMIN_USER_IDS`, `INTERNAL_PROXY_SECRET`; optional `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`/`GITHUB_CLIENT_SECRET`.
  - api (Railway): `DATABASE_URL`, `REDIS_URL`, `AUTH_ISSUER`, `AUTH_JWKS_URL`, `CORS_ORIGINS`, `UNSUBSCRIBE_SECRET`, `VAPID_PUBLIC_KEY`, `INTERNAL_PROXY_SECRET`, `S3_*`; optional `SENTRY_DSN`, `ANTHROPIC_API_KEY`, `EMAIL_PROVIDER`.
  - worker (Railway): `DATABASE_URL`, `REDIS_URL`, `UNSUBSCRIBE_SECRET`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, `WEB_BASE_URL`, `API_BASE_URL`, `BACKUP_ENABLED`, `S3_*`; optional `SENTRY_DSN`, `EMAIL_PROVIDER`, `RESEND_API_KEY`, `EMAIL_FROM`.
- [ ] `INTERNAL_PROXY_SECRET` set to the same random value on api and web (trusted client-IP header).
- [ ] `ADMIN_USER_IDS` set on web (`docs/runbooks/fantasy-scoring.md`).
- [ ] VAPID keys set, if push is wanted (`docs/runbooks/notifications-setup.md`).
- [ ] Email verification enabled in Better Auth and Resend domain verified, if email is wanted.

## Legal and content
- [x] Privacy, Terms and About pages reviewed against the free set-up. 2026-12-30.
- [x] Contact email set in `apps/web/src/app/(legal)/legal.tsx`. 2026-12-30.
- [ ] Privacy processors match what is enabled (Resend, Anthropic, Sentry only if their env vars are set).
- [ ] **User signs off the news feed terms (BBC Sport, Autosport, Motorsport.com, RaceFans): headline + 280-char excerpt + link out.** Photos are hidden; showing them (`photos` on `NewsCard`) needs each publisher's image terms checked too.

## Cutover (`docs/runbooks/cutover.md`)
- [x] Old app tagged `legacy-final`; `legacy` branch deleted. 2026-12-17.
- [ ] Staging soak: 48 h with synthetic checks, zero Sev1 (or the documented no-staging fallback).
- [ ] Production deploy: migrations on api deploy, then api, worker, web; smoke checks pass (`/readyz`, freshness, one live replay, sign-up/sign-in).
- [ ] Domain points to Vercel; old host redirects for 90 days.
- [ ] First week: daily review of errors and cost.
