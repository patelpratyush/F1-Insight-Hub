# Starting the jobs on time

Status: **ready to set up, not deployed.** Checked 2026-12-31.

## The problem

`scheduled-jobs` should start every hour. On 2026-12-31 GitHub started 3 of about 19 due runs, up to hours apart. That isn't a mistake in the
set-up: GitHub says that scheduled runs ["can be delayed" and that "some queued jobs may be dropped"](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
Runs started through its API or by hand come at once, as all 17 of that day did.

Nothing is lost by it, as each run does all that is due. But results of a race can be hours late.

## The timer

`apps/timer` is a Cloudflare Worker of about 150 lines. At the times of GitHub's own schedule it asks GitHub to start `scheduled-jobs`. GitHub's schedule stays on as the fallback.

| Question | Answer |
|---|---|
| Two runs at once? | No, by three separate means. The timer looks first, and leaves it if one is running or ran in the last 15 minutes. If GitHub's own start comes in the second between that look and the request, the workflow lets one work and the other wait, and the second then finds nothing due. And in the database only one run can hold the lease, even if eight ask in the same moment (tested) |
| GitHub doesn't answer? | Four attempts, after 5, 15 and 40 seconds. It looks again before each, so a request that got through after all doesn't make a second run |
| GitHub says "too many requests"? | It waits as long as GitHub asks (`Retry-After`, else `X-RateLimit-Reset`, else a minute). If that is over 10 minutes it leaves it to the next start |
| It fails for good? | The event shows as failed at Cloudflare, with the reason in its log. The next is at most an hour later |
| It stops altogether? | Two watchers, below. The jobs still run on GitHub's schedule |
| Who can start it? | Only its own clock. It has no web address |
| Can the token get out? | It is a Cloudflare secret, goes to `api.github.com` only and follows no redirect. Every message is worded by us: neither GitHub's answers nor a library's errors are passed on. Tested with a planted token, also in Cloudflare's own runtime |
| What does its token allow? | Starting, stopping and re-running workflows of this repository, switching them on and off, and deleting their logs and caches. Not reading secrets, not changing code. GitHub offers nothing narrower |
| Does it back up the database? | Yes, the first run that finds the last backup 22 hours old, as with GitHub's schedule |

## What it costs

| | Use | Free |
|---|---|---|
| Cloudflare Worker | 24 to 48 events a day, 3 requests each, well under 1 ms of computing | [100,000 a day, 50 requests and 10 ms each](https://developers.cloudflare.com/workers/platform/limits/). Past it events are refused, not charged |
| Cloudflare cron triggers | 2 | 5 |
| GitHub Actions | About 1,150 runs a month | No limit for public repositories |
| Neon | About 26 CU-h a month: 1,150 runs, 5 to 6 minutes awake each, at 0.25 CU. Visitors come on top | 100 |
| R2 | A backup a day, 30 kept: under 0.2 GB | 10 GB |

**Expected: $0 a month.** The numbers are worked out, not measured. Look at Neon's usage after the first week. If it heads for over 80, take the second line out of
`crons` in `apps/timer/wrangler.jsonc` and deploy again.

## Watching it

| | Notices | Needs |
|---|---|---|
| **GitHub** (`timer-works` in `scheduled-jobs.yml`) | The timer hasn't started a run for 4 hours: red run, email from GitHub | Variable `JOBS_TIMER` = `on`. It hangs on GitHub's schedule, so it can take hours itself |
| **[healthchecks.io](https://healthchecks.io/pricing/)** (recommended) | No call from the timer for 2 hours, or a call that says it failed: email at once. Independent of GitHub and Cloudflare | A free account (20 checks, $0) and the secret `HEARTBEAT_URL` |

The timer calls that address after each start and sends nothing but the call itself. If healthchecks.io is away, the jobs start all the same.

## Setting it up on a phone, about 15 minutes

Everything happens in the browser. Use the browser's "desktop site" if a menu is missing. Keep the token on the clipboard only: not in a note, a chat or a screenshot.

**A. Token at GitHub**

1. Open [this link](https://github.com/settings/personal-access-tokens/new?name=f1-jobs-timer&description=Starts%20scheduled-jobs%20on%20time&expires_in=365&actions=write).
   It [fills in](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) the name `f1-jobs-timer`, 365 days and the permission.
2. Repository access: **Only select repositories** > `F1-Insight-Hub`.
3. Check Permissions: **Actions: Read and write**, and "Metadata: Read-only", which comes by itself. Nothing else.
4. Generate token > confirm > **copy** it. It is shown only once.
5. Put the day it expires in your calendar.

**B. Worker at Cloudflare**

6. [dash.cloudflare.com](https://dash.cloudflare.com) > **Workers & Pages** > Create application > import a repository from **GitHub**. If it offers a paid plan, stay on **Free**.
7. GitHub asks what Cloudflare may see: **Only select repositories** > `F1-Insight-Hub`.
8. Choose the repository and fill in:

   | Field | Value |
   |---|---|
   | Name | `f1-jobs-timer` (exactly, or the build stops) |
   | Production branch | `main` |
   | Build command | leave empty |
   | Deploy command | `npx wrangler@4 deploy` |
   | Root directory (may be under "Advanced") | `apps/timer` |
   | Build variable | `SKIP_DEPENDENCY_INSTALL` = `1` |

9. Save and Deploy. Green after about a minute.
10. The Worker > **Settings** > Variables and Secrets > **Add** > type **Secret**, name `GITHUB_TOKEN`, paste the token > **Deploy**.
11. Settings > **Build** > Branch control: untick **Enable Preview Builds**. Then Build watch paths: include `apps/timer/*` instead of `*`, so that other merges don't deploy it again.

**C. See that it works**

12. After the next :23 past the hour, GitHub > Actions > scheduled-jobs shows a run called **"scheduled-jobs (timer)"**. A new Worker can take 15 minutes to begin.
    If not: the Worker > Logs says why.

**D. Watchers**

13. GitHub > the repository > Settings > Secrets and variables > Actions > **Variables** > New: `JOBS_TIMER` = `on`. Only after step 12.
14. [healthchecks.io](https://healthchecks.io) > sign up with your email > Add Check. Name `f1-jobs-timer`, schedule Simple, **Period 1 hour, Grace Time 1 hour**. Look under Integrations that email is on. Copy the check's ping URL.
15. Cloudflare, as in step 10: secret `HEARTBEAT_URL` with that address.

Cloudflare then deploys `apps/timer` by itself when a merge to `main` changes it. That uses about a minute of the 3,000 free build minutes a month.

**On a computer instead:** `cd apps/timer`, `pnpm dlx wrangler@4 login`, `pnpm dlx wrangler@4 deploy`, `pnpm dlx wrangler@4 secret put GITHUB_TOKEN` in place of B.

## If it stops

Cloudflare > Workers & Pages > `f1-jobs-timer` > Logs. "The token has expired" is the likely one: make a new one (A), then put it in the place of the old one (step 10).
Meanwhile GitHub's schedule carries on as before.

**To take it away:** Cloudflare > the Worker > Settings > Delete, delete the token at GitHub, and remove the variable `JOBS_TIMER`. To take back Cloudflare's view of the repository:
[github.com/settings/installations](https://github.com/settings/installations). Nothing else depends on it.

## Why not something else

| | |
|---|---|
| Vercel Cron | [Once a day on Hobby](https://vercel.com/docs/cron-jobs/usage-and-pricing), at some time within the hour |
| [cron-job.org](https://cron-job.org/en/) | Free and would do, but the token would lie with a further company |
| A server that is always on | Costs money each month |
