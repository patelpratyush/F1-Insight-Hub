# Architecture: three options, one recommendation

**Recommended and built: Option A, $0 a month.** Sources for every limit: [hosting-comparison.md](hosting-comparison.md).

| | A: free (**chosen**) | B: small budget | C: long term |
|---|---|---|---|
| Monthly cost | **$0** | $5 to $10 | About $50 and up |
| Cold start | Some seconds after a quiet spell (not measured on Vercel yet); saved data covers it | None | None |
| Reliability | Good for a portfolio. No SLA | Good. One provider to depend on | Best: paid support, backups by the provider |
| If the backend is down | Site keeps working on saved data | The same | The same |
| Performance | Cached pages fast; first uncached call slow | Steady | Steady, room to grow |
| Scale | About 1M requests a month, then paused | Hundreds at once | Tens of thousands |
| Live timing | **No** | Yes (needs a paid OpenF1 key for real time) | Yes |
| Background jobs | GitHub Actions, hourly | Always-on worker, every minute | Always-on worker, several copies |
| Storage | 1 GB database, 10 GB files | The same or more | As needed |
| Upkeep | Low: a look once a month | Low | Medium |
| Moving there from Railway | Done in this branch | An hour: same containers | A day |
| Lock-in | Low: standard Postgres, S3, containers | Low | Low |
| Billing risk | Only R2 beyond 10 GB | Usage above $5 is billed; set a limit | Real: set spending limits |
| Commercial use | **No** (Vercel Hobby and the data licences) | **No** (the same) | Vercel yes; the data still needs its own agreement |

## Option A: $0

```mermaid
flowchart LR
  V[Visitor] --> W["Web: Next.js<br/>Vercel Hobby, existing project"]
  W -->|"fetch, 60 s cache"| A["API: FastAPI<br/>Vercel Hobby, second project"]
  V -->|telemetry, simulations| A
  W -. "API slow or down" .-> S["Saved data<br/>static files, 3.6 MB"]
  W -->|sign-in, auth schema| P[(Neon Postgres<br/>us-east-1)]
  A --> P
  A -->|lap traces| R[(Cloudflare R2)]
  G["GitHub Actions<br/>hourly jobs"] --> P
  G -->|traces, daily backup| R
  G --> X[Jolpica, OpenF1,<br/>Open-Meteo, news feeds]
```

- A and P are in the same city (Vercel `iad1`, Neon `aws-us-east-1`), so queries take a few milliseconds.
- No Redis. Caches and rate limits live in each API process. That makes limits looser: with four processes, four times as loose.
- Nothing runs all day, so nothing has to be kept awake.

**What you give up:** live timing; updates within minutes (they come hourly, half-hourly from Friday to Monday); alerts at the exact
minute; and commercial use.

## Option B: $5 to $10

```mermaid
flowchart LR
  V[Visitor] --> W[Web: Vercel Hobby]
  W --> A
  subgraph Railway Hobby
    A[API container] --- D[(Redis)]
    K[Worker, always on] --- D
  end
  A --> P[(Neon Free)]
  K --> P
  A & K --> R[(Cloudflare R2)]
  W -.-> S[Saved data]
```

[Railway Hobby](https://docs.railway.com/pricing/plans) is $5 a month and includes $5 of use. The two containers use about 0.3 GB of memory between
them. Postgres stays on Neon's free plan, but an always-on worker keeps it awake: at 0.25 CU that is about 180 CU-h a month, over
the free 100. So either move Postgres to Railway too, or pay Neon's usage price ([$0.106 per CU-h](https://neon.com/docs/introduction/plans),
about $19 a month at that size). Switch from A to B by deploying `infra/docker/*.Dockerfile` with the same variables, setting
`REDIS_URL` and `TRUSTED_PROXY_HOPS=2`, pointing `API_BASE_URL` at it, and turning `SCHEDULED_JOBS` off.

**Worth it when** you want live timing.

## Option C: long term

```mermaid
flowchart LR
  V[Visitor] --> F[CDN] --> W[Web: Vercel Pro]
  W --> L[Load balancer] --> A1[API] & A2[API]
  A1 & A2 --> D[(Managed Redis)]
  A1 & A2 --> P[(Postgres with a replica<br/>and point-in-time restore)]
  Q[Workers, one queue each] --> D & P
  Q --> R[(R2)]
  A1 & A2 --> R
  O[Metrics, traces, alerts] --- A1 & Q
```

[Vercel Pro](https://vercel.com/pricing) $20, containers about $15 to $20, [Neon Launch](https://neon.com/docs/introduction/plans) by use, Redis and
monitoring a few dollars each. Needs its own staging copy and spending limits. **Worth it only** with real users and an agreement
for the data: Jolpica and OpenF1 are licensed for non-commercial use.

## Why A

The aim is a site a recruiter can open on any day. What decides that is what happens when a free service sleeps, is paused or
disappears, not which one is quickest. With A:

1. The pages, 3D car, three replayable sessions, results, predictions and strategy work with **no backend at all**.
2. Every provider except R2 stops instead of charging.
3. Leaving any one of them means changing one or two variables: plain Postgres, S3, HTTP and containers throughout.

Runner-up for the API: Cloud Run. Technically better (containers, streaming), but it needs a card and has no hard spending cap.

## What each kind of data does

| | Examples | Kept in | Browser and CDN | In the saved data? |
|---|---|---|---|---|
| **1. Never changes** | Lap traces, laps and circuits of finished sessions; car model; season files | R2, Postgres; model with the site | 1 year, `immutable` | Three sessions; the full model |
| **2. Changes slowly** | Calendar, drivers, teams, past results | Postgres | 1 min in the browser, 5 min in the CDN, then refreshed in the background | Yes |
| **3. Changes often** | Standings, news, weather, predictions in race week | Postgres, by the jobs | The same; pages refresh every minute | Yes, with its date shown |
| **4. Live** | Timing during a session | Redis | Never cached | No, and never imitated |
| **5. Private** | Accounts, favourites, teams, settings | Postgres | `private, no-store` | **Never.** A test fails if a file answers anything but the listed public routes |
| **6. Costly to work out** | Predictions, circuit shape, corner analysis, strategy | Predictions in Postgres; the rest when first asked, then in the CDN for a year | Browser 1 h, CDN 1 year, cleared by each deployment | Yes, with the strategy model itself |

## The saved data

`apps/web/public/saved/` holds 356 untouched answers of the public API (3.6 MB). The web app asks the API first. If that fails or takes
too long, it uses the last good answer it still has in memory, or else the saved one, and shows a yellow line with the date and
time. Nothing saved is ever shown as live, and what isn't saved says so.

What counts as a failure, and what happens then (`apps/web/src/lib/saved-data.ts`):

| The API | Saved data for | Asked again |
|---|---|---|
| Can't be reached, is too slow (8 s on the server, 12 s in the browser), or its answer stops halfway | Everything | After about 30 s, then 1, 2 and at most 4 minutes |
| Is hidden behind a host's page: a browser check, a sign-in page, any HTML | Everything. The check is never answered or worked around | The same |
| Answers 429, or 503 with `Retry-After` (database or telemetry files out of reach) | That request only | When `Retry-After` says, not before |
| Answers 500 | That request only | After about 30 s, then less and less often |
| Answers 401, 403, 404 or 422 itself | Nothing: that is an answer | |
| 503 without `Retry-After` | That request only: the feature is switched off | |

- When the wait is over one request tries, and the others wait for its result. Waits differ a little per visitor.
- A page that shows saved data looks by itself whether the API is back, at most ten times and only while it is being looked at.
  A replay that is playing isn't interrupted.
- Requests with a sign-in, and requests that change something, never use or leave a copy. Nor does live timing.
- A page from the site's own cache that is over 20 minutes old asks the API once. If the API is there the page is renewed,
  otherwise it says how old it is.

Refresh it now and then, against a running API with the data you want: `pnpm saved-data`, look at the diff, commit. It is not
automatic on purpose: it goes into a public repository.
