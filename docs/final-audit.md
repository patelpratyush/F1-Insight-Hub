# Final audit, 2027-01-01

Everything that runs or is stored, looked at once more before calling F1 Insight Hub finished. "Fixed" means in a pull request of that day; see it for the tests.

## Findings

| | Area | Finding | State |
|---|---|---|---|
| **Critical** | Infrastructure | Vercel paused the site and the API for up to 41 minutes: the account's projects had used up their processor time together ([what happened](deployment/production-status.md)) | Back up. Less is used since #51, and [more is saved](deployment/cpu-audit.md) with #54 and #55. **Owner:** set a spending cap |
| **High** | Backup | From January 13 the daily backup would have deleted the original 2026 backups, the only copies | Fixed in #52 |
| **High** | Infrastructure | A home page visit made over 50 requests to load other pages ahead, each costing processor time of the free plan | Fixed in #51 |
| **High** | Monitoring | Nobody was told that the site was down | Fixed here: checked with every scheduled start, GitHub sends an email. Starts can be hours apart until the timer is on |
| **High** | Speed | Most pages asked the API anew for every visitor, since December 30. Standings once took 6.5 s, when the API had to start. First fixed for Standings only, which did not work | Fixed in #55 |
| **High** | Infrastructure | Each start of the API cost 3.7 s of processor time | Fixed in #54: 1.4 s |
| **Medium** | Deployments | Changing the script that skips builds built both projects | Fixed here |
| **Medium** | Jobs | GitHub starts only some of the hourly runs: 6 in 24 hours | Ready since #44. **Owner:** switch on the timer |
| **Medium** | Security | GitHub's push protection and the rules for `main` are off | **Owner** |
| **Medium** | Backup | One key can both write and delete backups, and all copies are in one account | **Owner:** the lock and the copy in the [runbook](runbooks/restore-drill.md#the-originals-from-2026) |
| **Medium** | 3D | Never measured on a real phone or computer | **Owner** ([how](3d-experience/performance-benchmark.md#on-your-own-devices)) |
| Low | Search engines | No sitemap, no robots file, no picture for shared links; six pages without a title | Fixed here |
| Low | Errors | Unknown addresses got the framework's bare page | Fixed here |
| Low | Speed check | Lighthouse in CI fails now and then by chance | Fixed: it now [really slows the connection down](performance.md#how-ci-measures) |
| Low | Unfinished | Three notification topics say "Coming soon": fantasy lock, fantasy scores, new predictions | Built in #56 |
| Low | Speed | Team colours come one by one, 11 requests when a page is renewed | Fixed in #55: no request at all |
| Low | Database | Ten indexes are covered by another one. They cost a little space and nothing else | Open: not worth a migration |
| Low | API | Without Redis, rate limits count per process | Accepted. A [firewall rule](deployment/cpu-audit.md#limits-without-redis) is ready for the costly requests |
| Low | Documentation | The launch checklist and the monitoring runbook describe Railway | Marked as such |

## Looked at and found in order

| Area | How |
|---|---|
| Frontend speed | Over 70 Lighthouse runs, and 28 on slowed-down connections ([results](performance.md)) |
| Backend speed | Answers in 0.15 to 0.3 s when awake. Starting costs about 1 s of processor time |
| Database | The large tables (laps, lap files) are read through an index, a session in under 1 ms. Lookups by driver scan small tables of about 2,000 rows. Lists take one or two queries, never one per row |
| API reliability | Seven kinds of failure simulated in a browser, 21 more in the API (#46) |
| Data | On December 31: all 985 race results equal Jolpica; 938 of 947 best race laps equal to the millisecond; 47 of 47 predictions repeat |
| Sign-in and security | Forged tokens, foreign origins and repeated wrong passwords are refused. Every public route has a rate limit. No known hole in a package that is deployed. Every commit is searched for credentials |
| Accessibility | Automatic checks (axe) on the main pages in CI, search and navigation by keyboard, reduced motion |
| Phones | 16 pages at 360 and 768 px without sideways scrolling, on December 31 |
| Jobs | 7 of 7 automatic runs green since then |
| Backup | Made on January 1, 3:56 PM EST, restored into an empty database: 46 of 46 tables |
| Costs | $0 apart from Vercel Pro, which is $20 for all projects of the account. This one uses [about $2 of it](deployment/cpu-audit.md). Cloudflare R2 would charge past 10 GB; about 2 GB are used |

## When it is finished

F1 Insight Hub counts as finished when all of this is true:

- [x] #51, #52 and #53 are merged, and production is healthy afterwards
- [x] The limit behind the pause is known
- [x] #54 to #57 are merged, and `/healthz` shows starts well below 3 s: 1.8 s
- [x] #58 (race weekends, and who is called champion) is merged
- [ ] The [seven days of watching](deployment/stability-week.md) are passed: until January 8, 2027, 11:38 PM EST
- [ ] Vercel: spending cap, build machine and retention are set
- [ ] Secret scanning, push protection and the rules for `main` are on
- [ ] The timer has started runs on time for 24 hours
- [ ] The 2026 backups are locked, and one copy is outside Cloudflare
- [ ] One phone and one computer reach 30 and 55 frames a second in the replay, or the quality levels are changed until they do
- [ ] Somebody has made an account, signed out and signed in again

Nothing on this list needs new features. Everything marked Low and open can stay as it is.
