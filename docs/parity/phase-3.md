# Phase 3 parity checklist

Each legacy prediction and strategy feature, its equivalent in the rewrite, and the tests that
prove it. Paths are relative to the repo root (`file::test name`).

The legacy app trained per-request models and showed a fixed "Model Accuracy" figure. The rewrite
replaces that claim with published walk-forward backtest metrics (see below and `/methodology`):
no page claims accuracy beyond them.

| Legacy feature | New equivalent | Status | Proving tests |
| --- | --- | --- | --- |
| Driver predictor (`POST /predict/driver`, `DriverPredictor` page) | Team-plus-driver rating engine (Task 1); each driver's win, podium, points and DNF probability, expected position and 95% interval in the race prediction (Tasks 3, 4, 9) | done (one row per driver in the race view; no separate single-driver form) | `packages/core-py/tests/ratings/test_elo.py::test_rookie_rating_shrinks_toward_team_mean`, `::test_mechanical_dnf_does_not_penalise_driver`, `packages/core-py/tests/race_sim/test_simulate.py::test_stronger_rating_wins_more_often`, `apps/web/src/components/predictions/prediction-table.test.tsx` |
| Race predictor (`POST /predict/race`, `RacePredictor` page) | Immutable, reproducible prediction runs created after a race, after FP3 and after qualifying (Task 4); `GET /v1/predictions/{season}/{round}`, history and runs by id; prediction pages (Task 9) | done | `apps/worker/tests/test_predictions_job.py::test_run_replays_exactly_and_uses_the_qualifying_grid`, `::test_missing_qualifying_gives_predicted_grid_from_ratings`, `::test_run_row_cannot_be_updated`, `apps/worker/tests/test_scheduling.py::test_finished_fp3_enqueues_a_prediction`, `apps/api/tests/test_predictions_api.py::test_latest_run_with_probabilities_summing_to_one`, `apps/web/e2e/predictions.spec.ts` |
| Full grid prediction | Monte Carlo over the whole field (10,000 seeded simulations), official (qualifying) or predicted grid flagged by a badge, reduced fields supported (Tasks 3, 4, 9) | done | `packages/core-py/tests/race_sim/test_simulate.py::test_win_probabilities_sum_to_one`, `::test_reduced_field_of_14_works`, `::test_pole_sitter_advantage_larger_on_hard_to_overtake_track`, `packages/core-py/tests/race_sim/test_properties.py::test_probabilities_valid_for_any_rain_and_field_size`, `::test_reset_season_intervals_tighten_as_rounds_accumulate`, `apps/web/src/components/predictions/grid-source-badge.test.tsx` |
| Strategy simulator with AI (`POST /strategy/simulate`, Gemini text) | Seeded tyre strategy simulation (Task 6), `POST /v1/strategy/simulate` cached by parameter hash with rule errors as 422 codes (Task 8), Claude explanations behind a key with a deterministic summary otherwise (Task 7), simulator page (Task 10) | done (AI off until `ANTHROPIC_API_KEY` is set; the page labels "Auto-generated summary") | `packages/core-py/tests/strategy/test_rules.py::test_invalid_strategies_rejected`, `packages/core-py/tests/strategy/test_strategy_simulate.py::test_two_stop_beats_one_stop_when_degradation_is_high`, `::test_safety_car_reduces_expected_pit_loss`, `apps/api/tests/test_ai.py::test_timeout_falls_back`, `::test_budget_exhausted_falls_back_without_calling_claude`, `::test_prompt_contains_no_user_free_text`, `apps/api/tests/test_strategy_api.py::test_invalid_stint_returns_422_with_code`, `apps/web/src/components/strategy/strategy-builder.test.tsx`, `apps/web/e2e/strategy.spec.ts` |
| Multi-strategy comparison (`POST /strategy/compare`) | Up to 6 strategies compared on identical simulated races: mean, p10 to p90, delta to best and share of simulations fastest (Tasks 6, 8, 10) | done | `packages/core-py/tests/strategy/test_compare.py::test_compare_sorted_by_mean_and_delta_zero_for_best`, `apps/api/tests/test_strategy_api.py::test_simulate_returns_sorted_comparisons_with_fallback_explanation`, `::test_concurrent_identical_requests_compute_once` |
| Weather-driven tyre advice (rain factor, wet rules) | Rain probability from the forecast widens and shifts race predictions and raises DNF risk (Tasks 3, 4); wet races allow a single compound and slicks in the wet (or wets on a dry track) cost 8 s a lap (Task 6) | done | `packages/core-py/tests/race_sim/test_simulate.py::test_rain_widens_distribution_and_still_sums_to_one`, `apps/worker/tests/test_predictions_job.py::test_rain_probability_from_weather_rows_is_fractional`, `packages/core-py/tests/strategy/test_rules.py::test_wet_race_allows_single_compound`, `packages/core-py/tests/strategy/test_laptime.py::test_wrong_tyre_for_conditions_is_slow` |
| "Model Accuracy" figure | Walk-forward backtest 2014-2025 with Brier, log loss, rank correlation and calibration, normal and regulation-reset seasons scored separately, CI gate on model changes (Task 5), shown on `/methodology` (Task 10) | done | `packages/core-py/tests/backtest/test_runner.py::test_walk_forward_never_uses_future_data`, `::test_gate_fails_when_brier_worsens_over_two_percent`, `apps/worker/tests/test_backtest_gate.py::test_committed_baseline_passes_its_own_gate`, `apps/api/tests/test_predictions_api.py::test_backtests_latest_model_per_season_with_reset_flag` |

## Published backtest (model 1.0.0, 2000 simulations per race)

| Group | Races | Brier (win) | Brier (podium) | Log loss (win) | Rank correlation |
| --- | --- | --- | --- | --- | --- |
| Normal seasons | 191 | 0.0338 | 0.0783 | 0.1180 | 0.736 |
| Reset seasons (2014, 2017, 2022) | 61 | 0.0353 | 0.0814 | 0.1257 | 0.735 |

Guessing every driver equally in a 20-car field scores a win Brier of about 0.0475. Season quality
varies from 0.017 (2023) to 0.042 (2025). The backtest has no historical weather (rain 0).

## Budgets

- Strategy simulate load check (`apps/api/tests/load/strategy_simulate.py`): 50 concurrent calls
  (5,000 simulations x 3 strategies) p95 under 4 s, `/healthz` p95 under 50 ms during the burst.
- One strategy request: 5,000 simulations x 3 strategies under 1.5 s
  (`apps/api/tests/test_strategy_api.py`); at most 60,000 simulations per request; 20 requests per
  minute per IP.
- Strategy results render in under 3 s (`apps/web/e2e/strategy.spec.ts`).

## Not in Phase 3

- Legacy `POST /strategy/optimize` (search for the best strategy): replaced by comparing up to six
  user-built strategies; an optimiser can come later on the same core.
- Legacy circuit and race-weekend weather endpoints and panel: forecasts are ingested by Phase 1's
  weather job and feed predictions; no separate weather page.
- Historical weather in the backtest, per-team reliability priors and track-specific safety-car
  rates (documented as limitations on `/methodology`).
