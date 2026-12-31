# Starting the jobs on time

Status: **proposal**, nothing of it is set up. Checked 2026-12-31.

## The problem

`scheduled-jobs` should start every hour. On 2026-12-31 GitHub started 3 of about 19 due runs, up to hours apart. That isn't a mistake in the
set-up: GitHub says that scheduled runs ["can be delayed" and that "some queued jobs may be dropped"](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
Runs started through its API or by hand come at once, as all 17 of that day did.

Nothing is lost by it, as each run does all that is due. But results of a race can be hours late.

## The choices, all at $0

| | How often | Punctual | Needs | Verdict |
|---|---|---|---|---|
| GitHub's schedule, as now | Hourly on paper | No | Nothing | Keep as the fallback |
| **Cloudflare Worker with a cron trigger** | Up to every minute, [5 triggers free](https://developers.cloudflare.com/workers/platform/limits/) | Not promised in the documents | A GitHub token, kept as a secret in the Cloudflare account that already holds R2 | **Recommended** |
| [cron-job.org](https://cron-job.org/en/) | Up to every minute, free | The same | A new account, and the token with a third party | Second choice, no code |
| Vercel Cron | [Once a day on Hobby](https://vercel.com/docs/cron-jobs/usage-and-pricing), within the hour | No | | Too rare |
| A server that is always on | Any | Yes | Money each month | Against the aim |

## How it would work

1. A Worker of about 20 lines asks GitHub to start `scheduled-jobs`, hourly, and every half hour from Friday to Monday. That is under 50 requests a day of 100,000 free.
2. It holds one fine-grained GitHub token: this repository only, permission **Actions: read and write**, nothing else, for a year. If it leaked, someone could start or stop
   workflows, but not read secrets or change code.
3. `scheduled-jobs.yml` gets one more input, so that a run started this way may make the daily backup too. Today only GitHub's own schedule may.
4. GitHub's schedule stays. Two starts do no harm: only one run works at a time, and it finds nothing left to do.

**Cost:** none. The Worker only sends a request, far below the 10 ms of computing time allowed, and the free plan refuses requests past its limit. The database would be awake for about
24 runs a day instead of 5, about 24 of Neon's 100 free hours a month, as planned in [cost-monitoring.md](cost-monitoring.md).

**To undo it:** delete the Worker and the token.

**Yours to do, about 10 minutes:** make the token, and deploy the Worker in the Cloudflare dashboard. The token goes straight into Cloudflare, not into the repository or a chat.
