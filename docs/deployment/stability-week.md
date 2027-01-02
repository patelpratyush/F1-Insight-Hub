# Seven days of watching

Before F1 Insight Hub counts as finished it has to run for seven days without help. This says what is looked at, by whom, and what counts as good.

**Start:** the evening of January 1, 2027 (EST), once #57 was merged. **End:** January 8, 2027, 11 PM EST.
A later merge that changes the site or the API doesn't start the week again, unless it was needed because something broke.

## What to look at

| | Good | Where | Who |
|---|---|---|---|
| **Site and API are up** | No red `site-up`, no pause by Vercel | [scheduled-jobs](https://github.com/patelpratyush/F1-Insight-Hub/actions/workflows/scheduled-jobs.yml), emails from GitHub and Vercel | Anyone |
| **Jobs run** | No failed run. With the timer: at least 23 runs a day. Without: whatever GitHub starts, 6 or so | The same page | Anyone |
| **Backup** | One each day: `backup` with `success` in the summary of a run, at most 26 hours apart | The same page, in the run's summary | Anyone |
| **API starts** | `start;dur=` under 2,500 (milliseconds of processor time). First answer after a pause under 4 s | `curl -sD- -o /dev/null https://f1-insight-api.vercel.app/healthz`, and the times in the log of `site-up` | Anyone |
| **Pages come out of the cache** | Standings opened twice: the second time under 0.6 s | Browser or `curl` | Anyone |
| **Processor time** | This project's two parts together under 30 minutes in the week | Vercel > [Usage](https://vercel.com/dashboard/usage) > Fluid Active CPU, by project | Owner |
| **API errors** | Under 1% of requests answer 5xx | Vercel > `f1-insight-api` > Observability | Owner |
| **Cache at Vercel** | More than half of the API's requests are answered by the network | Vercel > `f1-insight-api` > Observability > Edge Requests | Owner |
| **Builds** | Under $1 in the week. Machine: Standard | Vercel > Usage > Build minutes | Owner |
| **Neon** | Under 20 CU-hours in the week (80 a month), under 0.5 GB | [Neon](https://console.neon.tech) > project > Usage | Owner |
| **R2** | Under 8 GB, and hardly growing | [Cloudflare](https://dash.cloudflare.com) > R2 > `f1-telemetry` > Metrics | Owner |

Menu names at Vercel, Neon and Cloudflare change now and then.

## When

| Day | What | Requests to production |
|---|---|---|
| 0 | Owner notes the four starting values: processor time of both projects, Neon CU-hours, R2 storage | None |
| 1 to 6 | A look at the list of runs. Only if one is red: [rollback.md](rollback.md), "Tell-tale signs" | None: the up-check makes 2 with each run anyway |
| 3 | Owner looks at the processor time. If it is over 15 minutes already, find out why before the week is over | None |
| 7 | All rows of the table. The day's values minus those of day 0 | About 10 |

No uptime service that asks every few minutes. Each request can start a sleeping machine, which costs more than the visitors do. If one is wanted all the same, let it ask for
`https://f1-insight-hub.vercel.app/manifest.webmanifest`. That is a plain file, costs no processor time, and a paused account answers there with an error too.

## How it ends

**Passed:** every row is good on day 7, and nobody had to step in.

**Starts again at day 0:** the site or the API was down for more than 10 minutes, a backup is missing, or data was lost or wrong.

**Does not count as a failure:** late starts by GitHub while the timer is off; sources of news or results that don't answer for some hours; a red Lighthouse check.

## Starting values

| | January 1, 2027, 11 PM EST |
|---|---|
| API starts | 1,757 and 1,865 ms of processor time. Before #54 the first answer after a pause took 5.0 to 5.3 s (three cases in the logs) |
| Standings | 0.25 to 0.30 s out of the cache. Before #55: 0.5 to 3 s |
| Jobs | Last failure December 31, 2026 |
| Backup | January 1, 3:56 PM EST, restored as a test |
| Processor time, Neon, R2 | To be filled in by the owner |
