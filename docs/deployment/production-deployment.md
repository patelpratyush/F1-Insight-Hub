# Going live for $0

Follow it top to bottom. About 90 minutes of your time, plus waiting for telemetry. Nothing here has been done yet: no account was
made, nothing was deployed, and Railway wasn't touched. Why this set-up: [free-architecture.md](free-architecture.md).

**Do this first, today:** [check the R2 backups](data-recovery.md#step-1-check-the-r2-backups-5-minutes-free-changes-nothing). Railway may delete
its copy around 2027-01-19.

## Two stages

- **Stage 1, 10 minutes, no new account:** put this branch live on the existing Vercel project. The site then works on saved data:
  3D garage, replays, results, predictions, strategy. Sign-in says accounts are unavailable. **You could share it at this point.**
- **Stage 2:** database, API and jobs. Then everything works and the data stays up to date.

## Checklist

- [ ] R2 backup found and downloaded
- [ ] Old secrets copied from Railway and Vercel
- [ ] Stage 1: branch reviewed, CI green, merged; site opens
- [ ] 1 Accounts made
- [ ] 2 Database made, limited to 0.25 CU
- [ ] 3 R2 tokens and billing alert
- [ ] 4 Variables ready
- [ ] 5 Data restored
- [ ] 6 API deployed
- [ ] 7 Jobs on
- [ ] 8 Web pointed at the new API and database
- [ ] 9 to 12 Checks pass
- [ ] 13 Reminder set to look at usage monthly
- [ ] 2025 telemetry repaired
- [ ] Railway kept until you are satisfied, then closed by you

## Stage 1: the site on saved data

1. Open a pull request from `claude/ecstatic-curie-tjesmx` to `main`. Vercel builds a preview: open it and look around.
2. When CI is green, merge. Vercel deploys `main`.
3. Check: `uv run python apps/api/scripts/check_deployment.py --web https://<your site>`

Pages show a yellow line, "Showing saved data from 30 December 2026", because the old API address no longer answers. That is right.
No migration runs: this branch has none.

## Stage 2

### 1. Accounts

| Account | Card? | For |
|---|---|---|
| Vercel (have it) | No | Second project for the API |
| GitHub (have it) | No | Jobs |
| Cloudflare R2 (have it) | On file already | Telemetry, backups |
| [Neon](https://neon.com) (**new**) | No | Database. Sign in with GitHub |

Choose the **Free** plan everywhere, and don't start a trial of a paid one.

### 2. Database

1. Neon > New project. Postgres **18**, region **AWS US East 1 (N. Virginia)**. Leave Neon Auth off.
2. Branches > main > Compute > Edit: set the **maximum to 0.25 CU**. Otherwise a busy hour uses up the free month faster.
3. Connect: copy the string twice, with "Connection pooling" **on** (API) and **off** (jobs, sign-in, restore).

### 3. Object storage

1. Cloudflare > R2 > Manage API tokens. Make two, both limited to the bucket `f1-telemetry`:
   **Object Read only** for the API, **Object Read & Write** for the jobs. Keep the old one until step 12 passes, then remove it.
2. Set a billing alert: [cost-monitoring.md](cost-monitoring.md#cloudflare-r2-the-one-that-could-charge).

### 4. Variables

The full list with sources: [environment-variables.md](environment-variables.md). Keep the values in a password manager.
Keep the **same** `BETTER_AUTH_SECRET`; make one new `INTERNAL_PROXY_SECRET` for web and API.

### 5. Restore the data

[database-migration.md](database-migration.md): one command, a few minutes. It ends with the row counts of every table.

### 6. API

1. Vercel > Add New > Project > the same repository. Name it, for example, `f1-insight-api`.
2. **Root Directory: `apps/api`**. Framework: FastAPI (found by itself from `apps/api/vercel.json`). Leave "Include files outside the root
   directory" on: the API needs `packages/`.
   Leave Install Command and Build Command alone, with their overrides **off**: `apps/api/vercel.json` sets both.
3. Add the API's variables (Production). Deploy. The build log must say ``Running "install" command: `uv sync …` `` and end with
   "The API starts from the installed packages." If it runs `pnpm install` instead, see [rollback.md](rollback.md#tell-tale-signs).
   A wrong variable stops the build and is named in the log.
4. Settings > Deployment Protection: the **production** address must be public.
5. Open `https://<api>.vercel.app/healthz`: `{"status":"ok"}`. Then `/readyz`: `"postgres":"ok"`.

### 7. Jobs

[scheduled-jobs.md](scheduled-jobs.md#turning-it-on). Start with the dry run.

### 8. Web

1. Vercel > web project > Environment Variables (Production): `API_BASE_URL`, `AUTH_DATABASE_URL`, `INTERNAL_PROXY_SECRET`.
2. Deployments > newest > Redeploy, **without** the build cache.

### 9. Is the site talking to the API?

```bash
uv run python apps/api/scripts/check_deployment.py --api https://<api>.vercel.app --web https://<your site>
```

It reads only, and ends with an error if something is wrong. The yellow "saved data" line must be gone from the home page.
In a browser, open a replay with the developer tools on: no red CORS errors.

### 10. Is telemetry there?

- `/telemetry` lists many sessions, not three. Open one that isn't Monaco 2026, Abu Dhabi 2026 or Japan 2025 (those come with the site).
- `/replay/2026/9` shows two cars moving, with the HUD filled.
- "Telemetry isn't enabled yet" means an `S3_*` variable is missing on the API.

### 11. Are the predictions right?

- `/predictions/2026/23` has 22 drivers, and the win chances add up to 100%.
- Under "Inside the simulation" it must say **"They give exactly the published chances."** That view re-runs the stored inputs with
  the stored seed, so anything else means the wrong model version or damaged data.
- The model itself: `uv run pytest packages/core-py` compares it with recorded results.

### 12. Is it healthy?

| Address | Good |
|---|---|
| `<api>/healthz` | 200. The program runs |
| `<api>/readyz` | 200, `postgres: ok`. 503: the database can't be reached |
| `<api>/v1/meta/freshness` | Each job with a recent `last_success_at` |
| GitHub > Actions > scheduled-jobs | Green, with a table of what is up to date |
| The site, signed in | Make an account, sign out, sign in; an old account still works |

### 13. Staying inside the free limits

[cost-monitoring.md](cost-monitoring.md): two minutes, once a month.

### 14. If a deployment goes wrong

[rollback.md](rollback.md). In short: Vercel > Deployments > last good one > Instant Rollback.

## From then on

- Merging to `main` deploys web and API. Nothing else to do.
- **A change with a database migration:** run it by hand before merging, against the direct address. Migrations only add, so the running
  version keeps working:
  `DATABASE_URL='<direct>' uv run --directory packages/db-py alembic upgrade head`
- Refresh the saved data after a few races: `pnpm saved-data` ([how](free-architecture.md#the-saved-data)).
- Real-device check of the 3D views: [performance-benchmark.md](../3d-experience/performance-benchmark.md#on-your-own-devices).
