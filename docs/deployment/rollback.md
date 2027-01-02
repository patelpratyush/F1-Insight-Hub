# Undoing a deployment

First ask: is it the **site**, the **API** or the **data**? The site keeps working on saved data when the API is broken, so there is
rarely a rush.

| Broken | Do this | Takes |
|---|---|---|
| Web pages | Vercel > web project > Deployments > last good > **Instant Rollback** | Seconds |
| API | The same in the API project | Seconds |
| Both, after one merge | Roll back **web first**, then API: the newer web may use answers only the newer API has | A minute |
| Jobs write bad data | Delete the variable `SCHEDULED_JOBS`, then fix | Seconds |
| A variable was wrong | Correct it, then redeploy. Rolling back alone uses the variables of that old deployment | Minutes |
| Data damaged, noticed soon | Neon > Branches > main > **Restore**, to a time before it. The free plan keeps 6 hours, so act at once | Minutes |
| Data damaged, noticed later | Restore a daily backup into a **new** Neon project with `move_database.py --backup backups/…`, then change the address | 15 minutes |
| New database is no good at all | Put the old addresses back ([database-migration.md](database-migration.md#going-back)) | Minutes |

A merge only makes a new deployment of the project it changed ([why](vercel-storage.md)). So look at the commit next to each
deployment first, and roll back only the project that has one from the bad merge.

After an Instant Rollback Vercel stops putting new merges live by itself. Merge the fix, then use Promote on that deployment.

## Rules

- **Never go back with the schema.** Migrations only add. Older code runs on the newer schema.
- Going back to before this branch isn't useful: that version needs the Railway API and shows errors without it.
- Don't force-push `main`. Use `git revert` and a pull request.
- After any rollback: `uv run python apps/api/scripts/check_deployment.py --api … --web …`

## Tell-tale signs

| You see | Usually |
|---|---|
| Yellow "Showing saved data" line | API down, paused or asleep for long. Check `/healthz`, then Vercel > Usage |
| The same, but `/healthz` is good | Open an API address in a private window. "Verifying your browser" means Vercel's bot protection: see the API project's Firewall page. Don't switch it off; find what sends so many requests |
| API answers 503 "Temporarily unavailable" | The database or the telemetry files don't answer. `/readyz` tells which: only the database makes it 503 |
| `/healthz` good, `/readyz` 503 | Database asleep for good (free hours used up) or wrong address |
| `No module named 'f1_api'`, every address 500 | The API was built without Python packages. Vercel sees `turbo.json` and runs `pnpm install` unless `apps/api/vercel.json` names the install command. Check that it does, then redeploy without the build cache |
| `402 DEPLOYMENT_DISABLED` on the site **and** the API | Vercel paused the account, usually because a limit of the free plan was passed. Look at [Usage](https://vercel.com/dashboard/usage) and your email for which one, and at each project's overview for **Resume**. Storage: delete old deployments ([guide](vercel-storage.md)). Nothing in the code fixes this, and a new deployment makes it worse |
| Nobody can sign in | `BETTER_AUTH_SECRET` changed, or `AUTH_DATABASE_URL` is the pooled address |
| Everyone gets 429 | `TRUSTED_PROXY_HOPS` isn't 1, or `INTERNAL_PROXY_SECRET` differs between web and API |
| CORS errors | `CORS_ORIGINS` isn't exactly the site's address |
