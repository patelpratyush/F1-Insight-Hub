# Runbook: incident response

Single-owner project: "on call" is the owner. Keep it simple and write things down.

## Severity
| Level | Meaning | Examples | Target |
| --- | --- | --- | --- |
| Sev1 | Site down or data at risk | web/api 5xx for everyone, data loss, leaked secret, auth broken | act now |
| Sev2 | Major feature broken | live timing or notifications down, ingestion stale > 2 h on a race weekend | same day |
| Sev3 | Minor or cosmetic | one page broken, slow but working | next working session |

## First 15 minutes
1. Confirm: open the site, `curl https://<api>/readyz`, `GET /v1/meta/freshness`.
2. Pick a severity.
3. Did it start with a deploy? Roll back (`docs/runbooks/rollback.md`) before debugging.
4. Leaked secret: rotate it first (provider dashboard, then Railway/Vercel variables, redeploy).
5. Look at logs (below), find the failing component, and stop the bleeding (rollback, disable
   the feature by unsetting its env var, e.g. `EMAIL_PROVIDER`, `ANTHROPIC_API_KEY`).
6. Start a timeline: note the time of each action.

## Where the logs are
- **Free set-up**: Vercel > API or web project > Logs; GitHub > Actions > scheduled-jobs; Neon > Monitoring.
- **api / worker** on Railway: Railway > service > Deployments > View logs (structured JSON; filter on
  `level`, event names such as `openf1_unavailable`). Metrics tab for CPU/memory/HTTP.
- **Postgres / Redis**: Railway > database service > Logs and Metrics.
- **web**: Vercel > Project > Logs (runtime) and Deployments > build logs; Observability for
  error rates.
- **Errors**: Sentry projects `f1-api` / `f1-worker` if `SENTRY_DSN` is set.
- **Status pages**: Railway, Vercel, Cloudflare, OpenF1, Jolpica (upstream outages).

## Comms
- Sev1/Sev2 lasting more than 30 min: post a short notice where users find you (site banner
  via a quick deploy, or the project's social/GitHub page): what is broken, workaround, next
  update time.
- Personal data exposed: assess within 72 hours whether the GDPR breach notification rules
  apply, and email affected users from the contact address on `/privacy`.

## After
Write a short post-incident note (what happened, impact, timeline, root cause, follow-ups) as
a GitHub issue labelled `incident`, and turn follow-ups into issues.
