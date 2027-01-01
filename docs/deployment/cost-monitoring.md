# Staying at $0

Once a month, two minutes. Limits from the official pages, read 2026-12-30 ([links](hosting-comparison.md)).

| Service | Look at | Free each month | Expected use | At the limit |
|---|---|---|---|---|
| Vercel (both projects together) | Usage | 4 h active CPU, 1M invocations, 360 GB-h memory | Well under a tenth for a portfolio. CPU comes first | Paused for up to 30 days, **no charge** |
| Neon | Project > Usage | 100 CU-h, 1 GB, 5 GB out | About 24 CU-h for hourly jobs, plus visits; 0.03 GB | Stopped until next month, **no charge** |
| Cloudflare R2 | R2 > Metrics | 10 GB, 1M writes, 10M reads | About 2 GB for 2025 and 2026 (64,900 laps at 30 KB), then 1 GB a season | ⚠️ **Charged** |
| GitHub Actions | Settings > Billing | No limit for public repositories | | Would be limited if the repository became **private** |

"Expected" is worked out from measured sizes and the schedule, not read from the dashboards. Check it after the first full month.
Filling both seasons took about 65,000 of R2's 1M writes.

**Where 24 CU-h comes from:** 24 runs a day keep the database awake about 8 minutes each (its work and 5 minutes until sleep) at 0.25 CU:
24 × 8 min × 30 days × 0.25. With the race weekend runs and visitors, expect 30 to 50. If it goes over 80, make the hourly schedule two-hourly.

## Cloudflare R2: the one that could charge

It has a card on file and no hard limit, so:

1. Cloudflare > Manage account > Billing > Notifications: usage alert for R2 storage at **8 GB**.
2. Lap traces grow by about 1 GB a season, so 10 GB is years away. The price past it is
   [$0.015 a GB each month, $0.0185 from 15 March 2027](https://developers.cloudflare.com/r2/pricing/): 1 GB too much is under 2 cents.
3. Reads can't be run up by visitors: finished laps are cached for a year in the CDN and in the API.
4. For no card at all, copy the bucket elsewhere and leave the `S3_*` variables out. Three replays still work.

## Rules that keep it free

- Never add a card to Vercel, Neon or Upstash. Without one they can only stop.
- Don't start "Pro trials". Don't add `ANTHROPIC_API_KEY`: strategy explanations have a built-in version that costs nothing.
- Neon maximum compute stays at 0.25 CU.
- **Non-commercial only**: no ads, sales or client work. That is a condition of Vercel Hobby and of the race data.
- No keep-alive pings. An uptime checker counts as one if it calls the API all day; once an hour on the **home page** is plenty.

- Vercel keeps at most 10 GB of deployments: [vercel-storage.md](vercel-storage.md) has the settings that keep it well below.

## If something runs out mid-month

The site carries on with saved data and says so. Wait for the new month, or move that one part
([free-architecture.md](free-architecture.md), option B).
