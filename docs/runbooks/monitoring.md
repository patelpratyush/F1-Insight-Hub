# Runbook: monitoring and alerts

> Written for Railway. For the free set-up see [cost-monitoring.md](../deployment/cost-monitoring.md). This still applies to an always-on host.

Production runs on Railway (api, worker, Postgres, Redis) and Vercel (web), see ADR 0004.
Monitoring uses Railway's built-in metrics and monitors plus a few manual checks below. There
is no Terraform for this (`infra/terraform` is stale); everything is set up in the dashboards.

Notification target for every monitor: the owner's email (Railway project settings >
Notifications). Optional: a Railway webhook to a chat channel.

## Monitors to create (Railway project > service > Metrics / Monitors)

| Monitor | Service | Threshold | Response |
| --- | --- | --- | --- |
| HTTP 5xx rate | api | > 1% of requests for 5 min | [5xx](#api-5xx-rate) |
| HTTP latency | api | p95 > 200 ms for 10 min (k6 SLO) | [latency](#api-latency) |
| Crash / restart | worker | any crash, or > 3 restarts in 1 h | [worker](#worker-crash-or-restart-loop) |
| Crash / restart | api | any crash, or failed `/readyz` healthcheck | [5xx](#api-5xx-rate) |
| CPU | Postgres | > 80% for 15 min | [Postgres](#postgres-cpu-or-disk) |
| Disk | Postgres volume | > 80% used | [Postgres](#postgres-cpu-or-disk) |
| Memory | Redis | > 80% of the limit | [Redis](#redis-memory) |

On Vercel: enable deployment failure notifications (Project > Settings > Notifications) and
check Observability > Errors during the first week.

Where Railway cannot alert (freshness, outbox, SSE lag) use the manual checks below: daily in
the first week after launch, then on every race weekend. Optional (cost-free): a free uptime
checker hitting `GET /readyz` every 5 min.

## Checks and responses

### api 5xx rate
1. Railway > `api` > Deployments > View logs, filter `level=error`; Sentry `f1-api` if enabled.
2. `curl https://<api>/readyz`: 503 means Postgres or Redis is unreachable; check those services.
3. Started right after a deploy: roll back (`docs/runbooks/rollback.md`).
4. Otherwise follow `docs/runbooks/incident-response.md`.

### api latency
1. Railway > `api` > Metrics: CPU and memory. Saturated: add a replica or raise the plan limit.
2. Postgres CPU high at the same time: see below (slow query).
3. Upstream-bound routes (live, strategy AI) are cached; a cold cache after a deploy recovers
   within minutes.

### worker crash or restart loop
1. Railway > `worker` > Deployments > View logs for the traceback.
2. Bad env var or missing secret after a change: fix it in Variables and redeploy.
3. Code regression: roll back the worker deployment. Ingestion and notifications catch up on
   the next cron tick; users see stale-data labels meanwhile.

### Postgres CPU or disk
1. Railway > Postgres > Metrics. For CPU, find slow queries:
   `select query, calls, mean_exec_time from pg_stat_statements order by total_exec_time desc limit 10;`
   (if the extension is enabled), or `select pid, now() - query_start, query from pg_stat_activity where state <> 'idle' order by 2 desc;`.
2. Disk: check the largest tables
   (`select relname, pg_size_pretty(pg_total_relation_size(relid)) from pg_statio_user_tables order by pg_total_relation_size(relid) desc limit 10;`).
   Telemetry belongs in R2, not Postgres. Grow the volume in Railway if needed.

### Redis memory
1. Railway > Redis > Metrics. Live keys expire 24 h after the last write
   (`docs/runbooks/live-session.md`); a stuck poller can keep a stream growing.
2. `redis-cli --bigkeys` to find the culprit; delete stale `live:<key>` streams only after the
   session ended.

### Ingestion freshness
`curl https://<api>/v1/meta/freshness` lists each job with `last_success_at`. Alert condition:
`standings` older than 2 hours, or `last_status = failed` 3 times in a row. Response:
`docs/runbooks/ingestion-lag.md`.

### Notification outbox backlog
Run against production Postgres (read-only):

```sql
select count(*) from notification_outbox
where status = 'pending' and next_attempt_at < now() - interval '15 minutes';
```

Expected: 0. Non-zero means the worker is not draining the outbox:
1. Check the worker is running and its logs for delivery errors (Resend 4xx/5xx, push 410).
2. Check `EMAIL_PROVIDER`, `RESEND_API_KEY` and `VAPID_PRIVATE_KEY` on the worker
   (`docs/runbooks/notifications-setup.md`).
3. Once fixed, the worker retries pending rows by itself; do not edit outbox rows by hand.

### SSE lag (live sessions only)
1. During a session, open `/live/<session id>` and watch "Updated Xs ago": it should stay under
   the poll interval (`OPENF1_POLL_SECONDS`, default 15 s) plus a few seconds. A stale banner
   after 15 s of silence means the poller or OpenF1 is behind.
2. `curl -N https://<api>/v1/live/<key>/stream` should print an event every poll.
3. Response: `docs/runbooks/live-session.md` (restart the poller; on the free OpenF1 tier, real
   time data is not available, see that runbook).
4. Capacity check before a big session: `uv run python apps/api/tests/load/live_fanout.py`.

### Backups
Daily `pg_dump` to R2 (bucket `f1-telemetry`, prefix `backups/`, 30-day retention), enabled with
`BACKUP_ENABLED` on the worker. Check that a new object appears every day; restore steps and the
drill log are in `docs/runbooks/restore-drill.md`.
