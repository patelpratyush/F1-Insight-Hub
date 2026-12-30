# Runbook: free hosting setup (ADR 0005)

Neon (Postgres), Upstash (Redis), Render (api), GitHub Actions (worker), Vercel (web), R2
(telemetry and backups). Secrets go into each dashboard directly; never into the repo or chat.

## 1. Neon
Create a project: Postgres 18, AWS US East 1. Copy the connection string **without pooling**
(the api and worker use asyncpg, which does not work through Neon's transaction pooler) and the
**pooled** one (for Better Auth on Vercel). Paste them as they are: the app accepts Neon's
`sslmode=require&channel_binding=require` URLs.

## 2. Restore the data
GitHub > Settings > Secrets and variables > Actions, secrets: `DATABASE_URL` (direct string),
`S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET` (the R2 values). Then Actions >
`restore` > Run workflow, confirm `restore-into-empty-database`. It refuses a non-empty database
and prints the restored row counts and schema version.

## 3. Upstash
Create a Redis database (free, AWS us-east-1). Copy its `rediss://` URL into the GitHub secret
`REDIS_URL`.

## 4. Render
New > Blueprint, pick this repository: it reads `render.yaml`. Fill the secret values it asks
for: `DATABASE_URL` (direct), `REDIS_URL`, the four `S3_*`, `INTERNAL_PROXY_SECRET`,
`UNSUBSCRIBE_SECRET`, `VAPID_PUBLIC_KEY` (same values as before; empty disables the feature).
Check `https://<service>.onrender.com/readyz` returns postgres ok and redis ok.

## 5. Worker (GitHub Actions)
Variables: `API_BASE_URL` = the Render URL, `WEB_BASE_URL` = `https://f1-insight-hub.vercel.app`,
`BACKUP_ENABLED` = `true`, `VAPID_SUBJECT`, and `WORKER_ENABLED` = `true` (the `worker` and
`migrate` workflows do nothing until it is set). Secrets: `UNSUBSCRIBE_SECRET`,
`VAPID_PRIVATE_KEY` if push is used. Run `worker` once by hand and read its log.

## 6. Vercel
Project settings > Environment Variables (Production): `AUTH_DATABASE_URL` = Neon's **pooled**
string, `API_BASE_URL` = the Render URL. Redeploy. Sign in once to check auth.

## Limits
Jobs every 5 to 15 minutes; no live timing; GitHub disables schedules after 60 days without
repository activity (re-enable `worker`); Upstash free monthly command limit; Render sleeps if
pings stop (first request then takes about a minute).
