# Free hosting, compared

Every figure was read on the linked official page on **2026-12-30**. Free tiers change: check the link before relying on one.
The choice made from this: [free-architecture.md](free-architecture.md).

**Free without a card**, and safe because they stop instead of charging: Vercel Hobby, Neon, Upstash, Supabase, Netlify, Cloudflare
Pages and Workers, GitHub Actions and Releases (public repository), Railway Free.
**Free amount, but billing details are needed**, so going over can cost money: Cloudflare R2, Google Cloud Run and Scheduler, AWS
Lambda, Oracle (for sign-up).
**Temporary**: the Railway trial (30 days or $5), Render's free Postgres (30 days).

## Web pages

| | Vercel Hobby ✅ | Cloudflare Pages / Workers | Netlify Free |
|---|---|---|---|
| Lasts | Permanent | Permanent | Permanent |
| Card | No | No | No |
| Limits a month | 1M invocations, 4 h of active CPU, 360 GB-h memory | 500 builds, 20,000 files of up to 25 MiB; Workers: 100,000 requests **a day** | 300 credits, shared by builds, traffic and compute |
| One request | 300 s, 2 GB | **10 ms of CPU** | By credit |
| Over the limit | Paused, no charge | Refused, no charge | Paused, no charge |
| Sleeps | Short cold start (functions only) | No | Short cold start |
| Terms | [**Personal, non-commercial only**](https://vercel.com/docs/limits/fair-use-guidelines) | No such rule on the pages read | No such rule on the pages read |
| For this app | Already here, Next.js runs unchanged | 10 ms isn't enough to render these pages or check a password | Would mean moving for less |
| Source | [plan](https://vercel.com/docs/plans/hobby), [functions](https://vercel.com/docs/functions/limitations) | [Pages](https://developers.cloudflare.com/pages/platform/limits/), [Workers](https://developers.cloudflare.com/workers/platform/limits/) | [credits](https://docs.netlify.com/manage/accounts-and-billing/billing/billing-for-credit-based-plans/credit-based-pricing-plans/) |

## API (FastAPI)

| | Card | Free amount | Sleeps | Going over | For this app |
|---|---|---|---|---|---|
| **Vercel Python functions** ✅ | No | The Hobby limits above, counted over all your projects; bundle up to 500 MB | Cold start; the app itself starts in 1.7 s here, not measured on Vercel | Paused, no charge | [FastAPI is supported directly](https://vercel.com/docs/frameworks/backend/fastapi). No streaming live timing |
| [Render](https://render.com/docs/free) | No | 750 h, 512 MB | After 15 min; **about a minute** to wake | Suspended; traffic is billed only if a card is on file | Works as a container, but a visitor would wait a minute |
| [Koyeb](https://www.koyeb.com/docs/faqs/pricing) | Unclear | One web service with a fraction of a CPU | Yes | Unclear | Too slow for simulations |
| [Google Cloud Run](https://cloud.google.com/run/pricing) | **Yes** | 2M requests, 180,000 CPU-s, 360,000 GiB-s | Cold start | **Charged. Budget alerts are not a cap** | Good fit, but not risk-free |
| [AWS Lambda](https://aws.amazon.com/lambda/pricing/) | **Yes** | 1M requests, 400,000 GB-s | Cold start | **Charged** | Needs an adapter and a gateway |
| [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | **Yes** | 2 ARM cores, 12 GB (halved in August 2026) | **Idle machines are taken back** | None if you stay on Always Free | A server to patch yourself; could be reclaimed |
| [Railway Free](https://docs.railway.com/pricing/free-plan) | No | $5 of usage, 3 services of 0.5 GB | Yes | Stopped | Too small for api, worker, Postgres and Redis together |
| [Hugging Face Spaces](https://huggingface.co/docs/hub/en/spaces-overview) | No | 2 CPU, 16 GB | After 48 h | Stopped | Docker appears to need the paid plan; meant for demos of models |

## Database (Postgres)

| | Neon ✅ | Supabase | Render |
|---|---|---|---|
| Lasts | Permanent | Permanent | **Deleted after 30 days** |
| Card | No | No | No |
| Storage | 1 GB a project | 500 MB | 1 GB |
| Compute | 100 CU-h a month (400 h at 0.25 CU) | Shared | Smallest size |
| Traffic out | 5 GB | 5 GB | Counted with the account |
| When idle | Sleeps after 5 min, wakes with the next query | **Paused after about a week; you restart it by hand** | |
| Connections | Pooler, up to 10,000 clients | Pooler | Direct |
| Over the limit | Stopped until next month, no charge | Restricted, no charge | |
| Near Vercel iad1 | Yes, `aws-us-east-1` | Yes | Yes |
| Source | [plans](https://neon.com/docs/introduction/plans), [sleep](https://neon.com/docs/introduction/scale-to-zero), [regions](https://neon.com/docs/introduction/regions) | [pricing](https://supabase.com/pricing), [pausing](https://supabase.com/docs/guides/platform/free-project-pausing) | [free](https://render.com/docs/free) |

Neon wins on one point: a quiet month doesn't switch it off for good, so nothing has to pretend to be a visitor.

## Cache and queue

| | Card | Free amount | Verdict |
|---|---|---|---|
| Memory in each API process ✅ | | | Enough. Limits are per process, not across all of them |
| CDN and Next.js cache ✅ | | In the Hobby plan | Takes most of the load |
| Jobs table in Postgres ✅ | | In the database | `ingestion_runs` already records what ran |
| [Upstash Redis](https://upstash.com/docs/redis/overall/pricing) | No (it charges by use once you add one) | 500,000 commands a month, 256 MB | Optional: set `REDIS_URL`. Live timing alone could use it up |

## Scheduled jobs

| | Card | Free amount | Verdict |
|---|---|---|---|
| **[GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)** ✅ | No | Free standard runners for public repositories, 6 h a job | Full Python. [Can start late, and stops after 60 days without repository activity](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) |
| [Vercel Cron](https://vercel.com/docs/cron-jobs/usage-and-pricing) | No | Once a day | Too rare for race weekends, and 300 s is too short for telemetry |
| [Cloudflare Cron](https://developers.cloudflare.com/workers/platform/limits/) | No | 5 triggers, 10 ms of CPU | Can't run Python jobs |
| [Google Cloud Scheduler](https://cloud.google.com/scheduler/pricing) | **Yes** | 3 jobs, then $0.10 each | Only a timer; still needs somewhere to run |

## Files

| | Card | Free amount | Verdict |
|---|---|---|---|
| **[Cloudflare R2](https://developers.cloudflare.com/r2/pricing/)** ✅ | **Yes** ([checkout](https://developers.cloudflare.com/r2/get-started/)) | 10 GB, 1M writes and 10M reads a month, traffic free | Already in use with this data. The one service here that **could** charge: [cost-monitoring.md](cost-monitoring.md) |
| [Supabase Storage](https://supabase.com/pricing) | No | 1 GB, 5 GB traffic | One season fits; pauses with the project |
| [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) | No | 1,000 files a release, 2 GiB each, no traffic limit | A free home for an archive. Not S3, so the API can't use it directly |
| Files with the site ✅ | | In the Hobby plan | 3.6 MB of saved data today |

If you ever want no card anywhere: leave the four `S3_*` variables out. The three saved sessions still replay; the rest say
telemetry isn't switched on.

## What was ruled out on purpose

No keep-alive pings, no second accounts to add up free tiers, nothing that gets round a provider's idle rules. The site copes
with sleeping services instead.
