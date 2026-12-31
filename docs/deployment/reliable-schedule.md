# Starting the jobs on time

Status: **ready to set up, not deployed.** Checked 2026-12-31.

## The problem

`scheduled-jobs` should start every hour. On 2026-12-31 GitHub started 3 of about 19 due runs, up to hours apart. That isn't a mistake in the
set-up: GitHub says that scheduled runs ["can be delayed" and that "some queued jobs may be dropped"](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
Runs started through its API or by hand come at once, as all 17 of that day did.

Nothing is lost by it, as each run does all that is due. But results of a race can be hours late.

## The timer

`apps/timer` is a Cloudflare Worker of about 80 lines. At the times of GitHub's own schedule it asks GitHub to start `scheduled-jobs`. GitHub's schedule stays on as the fallback.

| Question | Answer |
|---|---|
| Two runs at once? | No. It asks first, and leaves it if one is running or ran in the last 15 minutes. The workflow lets one run at a time, and `run_once` holds a lease in the database |
| GitHub doesn't answer? | Four attempts, after 5, 15 and 40 seconds. It looks again before each, so a request that got through after all doesn't make a second run |
| It fails for good? | The event shows as failed at Cloudflare, with the reason in its log. The next is at most an hour later |
| It stops altogether? | GitHub's own starts notice. If the timer hasn't started a run for 4 hours, the job `timer-works` is red and GitHub emails you. The data job runs all the same |
| Who can start it? | Only its own clock. It has no web address |
| What does its token allow? | Starting, stopping and re-running workflows of this repository, switching them on and off, and deleting their logs and caches. Not reading secrets, not changing code. GitHub offers nothing narrower |
| Does it back up the database? | Yes, the first run that finds the last backup 22 hours old, as with GitHub's schedule |

## What it costs

| | Use | Free |
|---|---|---|
| Cloudflare Worker | 24 to 48 events a day, 2 requests each, well under 1 ms of computing | [100,000 a day, 50 requests and 10 ms each](https://developers.cloudflare.com/workers/platform/limits/). Past it events are refused, not charged |
| Cloudflare cron triggers | 2 | 5 |
| GitHub Actions | About 1,150 runs a month | No limit for public repositories |
| Neon | About 26 CU-h a month: 1,150 runs, 5 to 6 minutes awake each, at 0.25 CU. Visitors come on top | 100 |
| R2 | A backup a day, 30 kept: under 0.2 GB | 10 GB |

**Expected: $0 a month.** The numbers are worked out, not measured. Look at Neon's usage after the first week. If it heads for over 80, take the second line out of
`crons` in `apps/timer/wrangler.jsonc` and deploy again.

## Setting it up, about 10 minutes

1. **Token.** GitHub > Settings > Developer settings > Fine-grained tokens > Generate. Name `f1-jobs-timer`, expiry one year, **Only select repositories**: this one.
   Repository permissions: **Actions: Read and write**. Nothing else (Metadata: read comes with it). Note the expiry in your calendar.
2. **Deploy**, on your computer, on `main`:
   ```bash
   cd apps/timer
   pnpm dlx wrangler@4 login                      # opens Cloudflare in the browser
   pnpm dlx wrangler@4 deploy
   pnpm dlx wrangler@4 secret put GITHUB_TOKEN    # paste the token when asked; it isn't shown
   ```
   Stay on the **Free** Workers plan. Never put the token in a file, a chat or the repository.
3. **Look.** After the next :23, Actions > scheduled-jobs shows a run called "scheduled-jobs (timer)". New triggers can take 15 minutes to work.
4. **Let GitHub watch it.** Settings > Secrets and variables > Actions > Variables: `JOBS_TIMER` = `on`. Only now, or it complains about a timer that isn't there.

## If it stops

Cloudflare > Workers > `f1-jobs-timer` > Logs. "The token has expired" is the likely one: make a new one, then step 2's last line again.
Meanwhile GitHub's schedule carries on as before.

**To take it away:** `pnpm dlx wrangler@4 delete`, delete the token, and remove the variable `JOBS_TIMER`. Nothing else depends on it.

## Why not something else

| | |
|---|---|
| Vercel Cron | [Once a day on Hobby](https://vercel.com/docs/cron-jobs/usage-and-pricing), at some time within the hour |
| [cron-job.org](https://cron-job.org/en/) | Free and would do, but the token would lie with a further company |
| A server that is always on | Costs money each month |
