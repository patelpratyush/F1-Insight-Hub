# Production status

Checked 2026-12-31, after the move from Railway. The site and the API answer from live data; the saved data is only a fallback.

| | Where | State |
|---|---|---|
| Site | https://f1-insight-hub.vercel.app | Up. 245 public pages opened, no error, typically in 0.3 s |
| API | https://f1-insight-api.vercel.app | Up. Database and lap files reachable. About 0.2 s an answer |
| Database | Neon | Restored, both seasons complete |
| Lap files | Cloudflare R2 | 117 of 118 sessions |
| Jobs | GitHub Actions, `scheduled-jobs` | On |

## Data

| | 2025 | 2026 |
|---|---|---|
| Races with results, prediction and tyre strategy | 24 of 24 | 23 of 23 |
| Sessions with lap data | 59 of 60 | 58 of 58 |
| Laps stored | 36,926 | 38,625 |
| Laps that open in the charts and in 3D | 31,846 | 33,039 |

The open one is Azerbaijan 2025, qualifying: OpenF1 has no laps for it ([what the site shows](scheduled-jobs.md#when-a-session-has-no-laps)).

Checked against Jolpica: every result; the pit laps of all drivers in nine races; and each driver's best race lap in all 47, where 938 of 947
are equal to the millisecond. The other nine are single drivers, not pairs that were swapped.

Faults in OpenF1's own data: Russell's car sent only zeros in Miami 2025, qualifying, so he has no traces there. Eight drivers in Monaco 2025,
Canada 2026 and Monaco 2026 have a stint too many.

## Speed of processing

83 sessions on GitHub's machines, with R2 and Neon:

| | Fastest | Typical | Slowest |
|---|---|---|---|
| Race | 29 s | 57 s | 76 s |
| Qualifying | 32 s | 39 s | 56 s |
| Sprint | 22 s | 24 s | 29 s |

Nearly all of it is waiting for OpenF1, which allows 30 requests a minute. It never refused one since all jobs share one queue.

## Accounts

Checked from outside: the sign-in service reaches its database, a wrong password and a foreign origin are refused, the API refuses forged tokens,
and private pages lead to the sign-in page. Not checked: making an account and signing in with an old one.

## 2027-01-01: down for up to 41 minutes

From about 6:49 PM EST Vercel answered `402 DEPLOYMENT_DISABLED` for the site and the API alike; at 7:30 PM both were back. That is a pause of the
account, not a fault in the code. Which limit it was can only be seen in the owner's [Usage page](https://vercel.com/dashboard/usage). It began within about a
minute of a merge that deployed both projects, and storage had been full the day before, so storage is the first suspect.

Since then: that kind of merge no longer deploys anything, pages ask the server far less ([performance.md](../performance.md)), and every scheduled start checks that
both are up and sends an email if not (`site-up` in `scheduled-jobs.yml`).

## Known limits

- **GitHub starts few of the hourly runs.** Of about 15 due in the night of 2026-12-31 it started 2, hours late. In a race weekend, results can be some
  hours late. Nothing is lost, as each run does all that is due. When it matters: Actions > scheduled-jobs > Run workflow.
- **No live timing.** It needs an always-on server and OpenF1's paid access.
- Rate limits count in each API process, as there is no Redis.
- Free for non-commercial use only. Limits and what happens at each: [cost-monitoring.md](cost-monitoring.md).

## Still to do by the owner

**Security**
- [x] The two API keys from 2025 are revoked, 2027-01-01
- [ ] GitHub > Settings > Advanced Security: secret scanning and push protection on. Our own check in CI sees a credential only after it was pushed; this stops the push
- [ ] GitHub > Settings > Rules > Rulesets: `main` only through a pull request, with `secrets`, `py`, `js`, `contract-drift`, `e2e` and `lighthouse` green

**Data**
- [x] First backup of the new database and a restore test, 2026-12-31: all 46 tables, columns, constraints and indexes as in production ([runbook](../runbooks/restore-drill.md))
- [x] The Railway backups (`backups/2026/`) are no longer removed after 30 days ([runbook](../runbooks/restore-drill.md#the-originals-from-2026))
- [ ] Lock them in Cloudflare and keep one copy elsewhere (same page)
- [ ] Optional: read-only credentials for the restore test ([runbook](../runbooks/restore-drill.md))

**Accounts**
- [ ] Make an account, sign out, sign in; try an old account

**Running it**
- [ ] The timer, 15 minutes, from a phone: [reliable-schedule.md](reliable-schedule.md)
- [ ] R2 alert at 8 GB, Neon's maximum compute at 0.25 CU, and a look at both after the first week ([cost-monitoring.md](cost-monitoring.md))
- [ ] Close Railway when satisfied
