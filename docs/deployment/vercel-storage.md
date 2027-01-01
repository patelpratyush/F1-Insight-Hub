# Keeping Vercel's storage free

Vercel keeps every deployment so that you can go back to it. On the free plan all of them together may take 10 GB. Above that,
[Vercel can stop new deployments](https://vercel.com/docs/deployment-storage) until there is room.

## What one deployment takes

Measured on 2027-01-01 with `vercel build`, the program Vercel itself runs:

| | Before | Now |
|---|---:|---:|
| API: one Python function | 190 MB (62 MB compressed) | 166 MB (46 MB compressed) |
| Site: five functions and the static files | 41 MB (17 MB compressed at most) | The same |

Vercel doesn't say which of the two figures it counts. The API is the big one either way. It is mostly number crunching
(numpy), the database driver and encryption, all in use.

What filled the storage was the number of deployments: each push stored a copy of **both** projects. On 2026-12-31 alone that
was about 31 copies of each, some 7 GB uncompressed. Of the six pull requests #40 to #45, one changed the API.

## What the repository does about it

- **Builds only what changed.** `scripts/vercel-skip.sh` compares a push with the last deployment of that project. A branch
  that wouldn't look any different from `main` isn't built either. Documentation, tests, worker and timer changes store
  nothing. In any doubt it builds. A skipped push shows
  as *Canceled* in Vercel, and the live version stays live.
- **"Redeploy" still works**, for instance after changing a variable: the same commit again is always built.
- **Leaves out 25 MB** of files the API never opens (`apps/api/scripts/trim_install.py`), then starts the API from what is left
  before it is deployed.

Replayed over the 113 deployments of the 30 days to 2027-01-01, 66 would have needed the site and 46 the API. That is about
10 GB instead of 26 GB a month uncompressed, 60% less (an estimate: with a copy of both projects for each push before).

Going back gets better too: the free plan
[goes back one deployment](https://vercel.com/docs/instant-rollback), and that is now the last version that really differed.

## Settings to choose in Vercel

Team **Settings > Build and Deployment > Deployment Retention Policy**, applied to all existing projects:

| Deployments | Now | Suggested | Why |
|---|---|---|---|
| Canceled | 30 days | 1 day | Nothing in them |
| Errored | 30 days | 1 week | Long enough to read the log |
| Pre-production (previews) | 30 days | 1 week | The newest preview of an open pull request is kept anyway |
| Production | 30 days | 30 days | To go back to |

If a duration isn't offered, take the next longer one. Whatever you choose,
[Vercel always keeps](https://vercel.com/docs/deployment-retention) the live deployment and, per project, the last three production
deployments and the last three of any kind. Deleted ones can be restored for a while under the project's **Settings > Security >
Recently Deleted Deployments**.

Look at **Usage > Deployment Storage** once a month. Above 7 GB, delete old previews of `f1-insight-api` first.

## Dependencies

Every direct dependency of the site is used. In the API three are in the function without being used there: `alembic` (1 MB, runs
migrations from your computer), `uvicorn` (small, for running the API outside Vercel) and `uvloop`, which the build brings along. They stay:
taking them out saves little and changes how migrations or local runs are started. `anthropic` (9 MB) is used only when
`ANTHROPIC_API_KEY` is set.
