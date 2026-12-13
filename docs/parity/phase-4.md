# Phase 4 parity checklist

Fantasy is new in the rewrite: the legacy app had no fantasy game, so there is no legacy
equivalent to match. Legacy `Favorites` and persisted selections are handled in Phase 5. This
page lists what Phase 4 ships, the tests that prove it, and the known limits. Paths are relative
to the repo root (`file::test name`).

| Feature | Rewrite | Status | Proving tests |
| --- | --- | --- | --- |
| Scoring rules and team validation | Pure `f1_core.fantasy` (rules, scoring, budget) | done | `packages/core-py/tests/fantasy/test_scoring.py`, `test_budget.py`, `test_fantasy_properties.py` |
| Pricing | `initial_prices` (from strength per ref) and `update_prices` (max 0.5M per round) | done | `packages/core-py/tests/fantasy/test_pricing.py`, `apps/worker/tests/test_fantasy_scoring.py::test_update_round_prices_moves_next_round_within_cap`, `::test_seed_prices_the_current_field_using_last_seasons_strength` |
| Team save with lock at qualifying (database clock) | `GET/PUT /v1/fantasy/me/team`, `GET /v1/fantasy/prices` | done | `apps/api/tests/test_fantasy_teams_api.py` (lock at and after the instant, concurrent saves, 422 codes) |
| Lock snapshots and idempotent scoring | `snapshot_picks_at_lock`, `score_race`, `tick_fantasy` (every 5 min) | done | `apps/worker/tests/test_fantasy_scoring.py` (snapshot not later edits, twice and 5x concurrent, DNS/DSQ, cancelled race, rule change) |
| Leagues with invite codes | `/v1/fantasy/leagues` create, join, list, detail, remove | done | `apps/api/tests/test_leagues_api.py`, `packages/core-py/tests/fantasy/test_invite.py` |
| Leaderboards | `GET /v1/fantasy/leaderboard` (global cached 60 s, league members-only) | done | `packages/core-py/tests/fantasy/test_leaderboard.py`, `apps/api/tests/test_leaderboards_api.py` |
| Team builder UI | `/fantasy/team` | done | `apps/web/src/components/fantasy/team-builder.test.tsx`, `apps/web/src/lib/fantasy-validate.test.ts` |
| Leagues and leaderboard UI | `/fantasy`, `/fantasy/leagues`, `/fantasy/leagues/[id]` | done | `apps/web/src/components/fantasy/leagues.test.tsx`, `apps/web/e2e/fantasy.spec.ts` (two users, two browser contexts) |
| Admin tools | `/v1/admin/fantasy/rules`, `/rules/{version}/activate`, `/rescore`, `admin_audit` table | done | `apps/api/tests/test_fantasy_admin.py`, `apps/worker/tests/test_fantasy_scoring.py::test_rescore_task_writes_requested_version_without_touching_old`, `apps/web/src/lib/admin-claim.test.ts` |
| Exit criterion: a mock weekend scores correctly end to end | `apps/worker/scripts/mock_weekend.py` | done | `apps/worker/tests/test_mock_weekend.py` (hand-computed: Alpha 303, Charlie 181, Bravo 140) |

## Known limits

- **No team value at purchase price (plan Review Focus 4).** A saved team is checked against
  current prices, so an edit must fit the budget at today's prices. The original purchase price
  of each pick is not stored: that needs a price column on `fantasy_picks`, which the plan's
  schema does not have (lead ruling: keep the plan schema). `GET /v1/fantasy/me/team` reports the
  team's cost at current prices.
- **A new season has no prices until its first results; round 1 cannot be played.** The field
  (drivers and constructors) is taken from what the database holds for the season: results,
  driver-team stints and standings. Phase 1 ingests no entry list, so before the first results
  arrive there is no field to price. Fix: ingest Jolpica's season driver and constructor lists
  and seed prices from them.
- **Prices can drift until a full star team fits the budget.** The "top 5 drivers + top 2
  constructors cost more than 100.0M" guarantee holds for initial prices only. After many rounds
  of `update_prices` (up to 0.5M per round each), cheap in-form picks rise and expensive
  out-of-form ones fall, so the gap can close. Accepted for now (lead ruling); watch it in the
  runbook.
- Initial prices use standings points as the strength stand-in until Phase 3 ratings are wired
  in (`initial_prices` already takes a plain `{ref: mu}` map). Rookies and new teams get the
  field's median price.
- League members are removed without a ban list: an owner removal rotates the invite code so the
  removed member cannot rejoin with the old one.
