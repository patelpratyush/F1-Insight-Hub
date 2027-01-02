# Staying at $0

> Since 2027-01-01 the Vercel account shows **Pro**. What that costs, and how to cap it: [below](#vercel-pro). All else here still holds.

Once a month, two minutes. Limits from the official pages, read 2026-12-30 ([links](hosting-comparison.md)).

| Service | Look at | Free each month | Expected use | At the limit |
|---|---|---|---|---|
| Vercel Hobby (**all projects of the account together**) | Usage | 4 h active CPU, 1M invocations, 360 GB-h memory | 1.3 h of CPU at 30 visits a day ([how](cpu-audit.md)) | All are paused, **no charge**. [It doesn't resume by itself](https://vercel.com/docs/plans/hobby) |
| Neon | Project > Usage | 100 CU-h, 1 GB, 5 GB out | About 24 CU-h for hourly jobs, plus visits; 0.03 GB | Stopped until next month, **no charge** |
| Cloudflare R2 | R2 > Metrics | 10 GB, 1M writes, 10M reads | About 2 GB for 2025 and 2026 (64,900 laps at 30 KB), then 1 GB a season | ⚠️ **Charged** |
| GitHub Actions | Settings > Billing | No limit for public repositories | | Would be limited if the repository became **private** |

"Expected" is worked out from measured sizes and the schedule, not read from the dashboards. Check it after the first full month.
Filling both seasons took about 65,000 of R2's 1M writes.

**Where 24 CU-h comes from:** 24 runs a day keep the database awake about 8 minutes each (its work and 5 minutes until sleep) at 0.25 CU:
24 × 8 min × 30 days × 0.25. With the race weekend runs and visitors, expect 30 to 50. If it goes over 80, make the hourly schedule two-hourly.

## Vercel Pro

$20 a month with $20 of use included, for all projects together. Past that it charges, so set a cap:

1. [Billing](https://vercel.com/dashboard) > Settings > Billing: is it a **trial** or paid? [A trial ends after 14 days and goes back to Hobby](https://vercel.com/docs/plans/pro-plan/trials) if there is no card. With a card, it starts to charge.
2. Settings > Billing > **Spend Management** > Add Budget: a small amount past the included $20, for example $5, with **Pause production deployments** on. [Without that it only sends messages](https://vercel.com/docs/spend-management), by default at $200.
   A pause takes some minutes to start, and the site is down until you end it.
3. Settings > Build and Deployment > **Build Machines**: Standard. The default may use up to 30 cores.

To go back: Settings > Billing > Cancel Pro. Do it only once the other projects are well below 4 hours of CPU together.

## Cloudflare R2: the one that could charge

It has a card on file and no hard limit, so:

1. R2 > the bucket > Metrics, once a month: stay under **8 GB**. Cloudflare's own usage alert may not be offered on a free account.
2. Lap traces grow by about 1 GB a season, so 10 GB is years away. The price past it is
   [$0.015 a GB each month, $0.0185 from 15 March 2027](https://developers.cloudflare.com/r2/pricing/): 1 GB too much is under 2 cents.
3. Reads can't be run up by visitors: finished laps are cached for a year in the CDN and in the API.
4. For no card at all, copy the bucket elsewhere and leave the `S3_*` variables out. Three replays still work.

## Rules that keep it free

- Never add a card to Neon or Upstash. Without one they can only stop. Vercel: see above.
- Don't add `ANTHROPIC_API_KEY`: strategy explanations have a built-in version that costs nothing.
- Neon maximum compute stays at 0.25 CU.
- **Non-commercial only**: no ads, sales or client work. That is a condition of Vercel Hobby and of the race data.
- No keep-alive pings. An uptime checker counts as one if it calls the API all day; once an hour on the **home page** is plenty.

- Vercel keeps at most 10 GB of deployments: [vercel-storage.md](vercel-storage.md) has the settings that keep it well below.

## If something runs out mid-month

The site carries on with saved data and says so. Wait for the new month, or move that one part
([free-architecture.md](free-architecture.md), option B).
