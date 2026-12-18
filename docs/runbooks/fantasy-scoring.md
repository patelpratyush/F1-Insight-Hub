# Runbook: fantasy scoring, pricing and admin

## How it runs

- **Lock.** A round locks when its qualifying session starts (race start if there is no
  qualifying), judged by the database clock (`clock_timestamp()`), never the api host's clock.
  The "current round" is the season's first race whose race session is not finished or
  cancelled. `PUT /v1/fantasy/me/team` returns `409 {"code": "LOCKED", "locks_at": ...}` after it.
- **`tick_fantasy`** (worker cron, every 5 minutes, `apps/worker/src/f1_worker/jobs/fantasy_scoring.py`):
  1. Seeds round 1 prices for the current year if the season has none (see "Prices").
  2. Snapshots every team's picks into `fantasy_pick_history` for each race whose lock has
     passed and whose race is not finished. Idempotent per (team, round).
  3. Scores each finished race that has race results and snapshots but no scores for the
     active rules version, then writes next-round prices.
- **Scoring** reads only snapshots, never live picks. A team that never saved before the lock
  has no snapshot and scores nothing that round (leaderboards count it as 0). Cancelled races
  are skipped. Scores are written with `ON CONFLICT DO NOTHING` under a per-race advisory lock,
  so re-runs and concurrent runs never duplicate rows or points.
- **Rules versions.** `scoring_rules` holds versions as JSON; exactly one is active. Each score
  row stores the version it used. Changing rules never edits old rows. Leaderboards count, per
  team and race, the newest version present.

## Prices

- Integer tenths of a million (`1000` = 100.0M budget). Drivers 5.0M to 30.0M, constructors
  8.0M to 30.0M. A team edit must fit the budget at current prices.
- **Round 1** (`seed_initial_prices`): the field is this season's drivers and constructors
  (from results, driver-team stints and standings); strength is their latest standings points;
  rookies and new teams get the median. Phase 3 ratings can replace points later.
- **Before the first results** the field comes from Jolpica's season driver and constructor
  lists (`entry_list_task`, daily at 03:05 UTC, `apps/worker/src/f1_worker/jobs/entry_list.py`).
  It waits for at least 20 drivers and 10 teams, then prices round 1; later entries are added
  without moving published prices, and it stops once the season has results. If Jolpica
  publishes the lists too late, round 1 stays unpriced: in the week before the first race check
  `curl https://api.jolpi.ca/ergast/f1/<year>/drivers.json` and `/v1/fantasy/prices`.
  `apps/worker/scripts/seed_fantasy.py` is test data only: never run it on production.
- **After each scored race** (`update_round_prices`): each price moves at most 0.5M towards a
  target set by its average points over the last 3 finished races.
- **Watch for price drift.** The guarantee that the 5 dearest drivers plus 2 dearest
  constructors exceed the budget holds for initial prices only; after many rounds a full star
  team can fit. Check it mid-season:

  ```sql
  with latest as (
    select distinct on (kind, ref) kind, ref, price from fantasy_prices
    where season_id = (select id from seasons where year = extract(year from now()))
    order by kind, ref, round desc)
  select (select sum(price) from (select price from latest where kind = 'driver'
            order by price desc limit 5) d)
       + (select sum(price) from (select price from latest where kind = 'constructor'
            order by price desc limit 2) c) as star_team_cost;  -- should stay above 1000
  ```

  If it falls under 1000, publish a corrected next-round price set (one insert per ref for the
  next round) rather than editing past rounds.

## Admin

- Admin endpoints need a JWT with `role: "admin"`. The web adds it only for users whose Better
  Auth **user id** is in `ADMIN_USER_IDS` (comma-separated; empty means no admins). It is never
  keyed on email: sign-up does not verify emails, so anyone could register an admin's address.
  Everyone else gets 403. Every admin action writes an `admin_audit` row (who, what, when,
  payload) in the same transaction.
- **Make someone an admin:**
  1. Find their user id: signed in, call `GET /v1/me` with their bearer token (`user_id` in the
     response), or look it up by email in Better Auth's table:
     `select id from auth."user" where email = '...';`.
  2. Vercel → the web project → Settings → Environment Variables → set `ADMIN_USER_IDS`
     (Production) to the comma-separated ids, then redeploy (it is read at runtime by the
     server, not at build time).
  3. The user signs out and in again (or waits up to 10 minutes for the token to refresh).
  To revoke, remove the id and redeploy; existing tokens keep the claim until they expire
  (10 minutes).
- **Change the rules for future races:**
  1. `POST /v1/admin/fantasy/rules` with the full rules JSON (same fields as
     `f1_core.fantasy.rules.ScoringRules`, without `version`). Creates the next version,
     inactive.
  2. `POST /v1/admin/fantasy/rules/{version}/activate`. Races scored from then on use it.
- **Rescore a race** (for example after a results correction or a new rules version):
  `POST /v1/admin/fantasy/rescore {"race_id": ..., "rules_version": N}`. Returns 202; the worker's
  `rescore_task` writes rows for version N and never touches older rows. Rescoring the same race
  and version again is a no-op (the job id is `rescore:<race>:<version>`), so to apply corrected
  results, rescore with a new version.

## Checks

- Exit criterion: `uv run pytest apps/worker/tests/test_mock_weekend.py` (a hand-computed sprint
  weekend: captain, DNF, DNS, DSQ, fastest lap). To see it on a local database:
  `DATABASE_URL=... uv run python apps/worker/scripts/mock_weekend.py` (seeds season 2090).
- Scoring did not run for a finished race: confirm the race session's status is `finished`,
  race results (`session_results`, type `R`) exist, and snapshots exist for that round
  (`fantasy_pick_history`). No snapshots means nobody had picks at lock time.
