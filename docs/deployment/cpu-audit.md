# Processor time and costs at Vercel

Measured on 2027-01-01 after the [pause](production-status.md), on local production builds with the full data. Production was only looked at, not tested under load.
Vercel's machines differ, so read the times as sizes, not as a bill.

## Where the time goes

| | Before | After | Change |
|---|---|---|---|
| **API starts** | 3.65 s each | 1.45 s. In production 1.50 to 1.87 s | #54. Vercel leaves out Python's translated files, so each start translated 1,000 files again |
| **Site starts** | 0.8 s each | 0.8 s | That is Next.js itself |
| **Loading pages ahead** | About 0.4 s a visit: 50 requests | None | #51, live |
| **Requests from the site to the API** | 74 for 15 pages, 19 when opened again | 14, then 0 | #55. Answers were meant to be kept and weren't, since December 30 |
| **Making a page** | 2 to 32 ms, 17 on average | 4 to 23 ms, 13 on average | #55 |
| **One API answer** | 2 to 10 ms | The same | Vercel's network keeps most answers for 5 minutes |
| **Checking that both are up** | | Up to 2.3 s each time | New with #53. About 40 minutes a month with the timer |

With few visitors nearly every visit meets sleeping machines. **So starts are the largest part, and answers the smallest.**

## Also looked at

| | Finding |
|---|---|
| Request filter (`proxy.ts`) | Runs for pages only, since #51. It sets the security policy and guards private pages. Doing that at build time would save 1 to 2 ms a page, but then the address of the API would be fixed in the build. Not worth it |
| Polling | None while all is well. In an outage a page asks again after 35, 70, 140 and then every 280 seconds, ten times, and only while it is being looked at. Live timing is off |
| Lap data | Laps are processed on GitHub, not at Vercel. Charts are kept for a year in Vercel's network once made |
| Simulations | The costly requests. Limited to 20 and 30 a minute for each visitor and process |
| Our tests | Everything heavy runs locally or on GitHub. The check after a merge was 20 requests and is now 8. Until January 1 there was much more, and it is part of the 42 minutes |
| Previews | Only for branches that change the site or the API (#45, #50, #53). Each new version starts new machines and empties the API's part of the network's memory |
| Limits for each process | See below |

## How old a page can be

An answer is kept in two places, one behind the other: by Vercel's network and by the site, 5 minutes each. Both hand out the old one once more while they fetch the new one.

| | A changed result shows after |
|---|---|
| A visitor every 30 seconds | 9.5 minutes on the race page and in the standings, 10 on the home page |
| Nobody for 21 minutes | The first visitor sees the old result for 0.9 s, then the page corrects itself |
| Nobody for 5 to 20 minutes | The first visitor sees the old result, the next one the new |
| The API is down | The last answer stays. After 20 minutes the page says from when it is |

Measured with the real site, API and database and a stand-in for Vercel's network, by changing a result in the database. The jobs that bring results run once an hour at best, so
10 minutes more matter little. Accounts, favourites, fantasy teams and live timing are never kept: tried with two accounts and a guest on the same pages.

## Limits without Redis

Each API process counts for itself, so somebody who reaches several at once gets several times the limit. Nothing private depends on it: sign-in has its own limits in
the database. What it could cost is processor time. Redis would be one more service for a small gain. Vercel's own firewall does it in front of the API, without code:
project `f1-insight-api` > Firewall > Configure > New Rule, for paths that contain `/scenario` or begin with `/v1/strategy/`, action Rate Limit, 60 seconds, 40 requests for
each IP address, then 429. [On Pro $0.50 for a million requests let through](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting); on Hobby one rule is free.
Only for these paths: the site's own server asks for the others, for all visitors at once.

## What a month on Pro would cost

Prices for Washington, read 2027-01-01: [processor $0.128 an hour, memory $0.0106 a GB-hour](https://vercel.com/docs/pricing/regional-pricing/iad1),
[requests $0.60 a million](https://vercel.com/docs/functions/usage-and-pricing), [builds from $0.0035 for a minute of one core, storage $0.10 a GB](https://vercel.com/docs/pricing).

| Visits a day, 5 pages each | 30 | 300 | 3,000 |
|---|---|---|---|
| Starts, both together (assumed) | Every visit | Every third | Every 20th |
| Processor time, before #54 | 2.6 h | 5.6 h | 11.2 h |
| **Processor time, after** | **1.3 h** | **3.0 h** | **7.8 h** |
| Its price | $0.17 | $0.39 | $1.00 |
| Memory, 2 GB assumed | $0.07 | $0.19 | $0.60 |
| Function requests | $0.01 | $0.08 | $0.81 |
| Network requests over the included million, 40 a visit | $0 | $0 | $5 |
| Builds: 28 of 2 minutes on 4 cores | $0.80 | $0.80 | $0.80 |
| Storage, 10 GB | $1.00 | $1.00 | $1.00 |
| **This project together** | **About $2** | **About $2.50** | **About $9** |

**Pro itself is $20 a month and includes $20 of use** for all projects of the account. So this project adds nothing to the bill as long as the others leave it about $3.
All other services stay at $0 ([cost-monitoring.md](cost-monitoring.md)).

**Builds can cost more than visitors.** New Pro accounts build on "Elastic" machines with up to 30 cores. The same 28 builds would then be up to $6, and 150 in a busy month
up to $32. Set the machine to Standard or Basic.

**Without Pro** this project would use a third of the free 4 hours at 30 visits a day, and three quarters at 300. It fits if the other projects leave it that much.
