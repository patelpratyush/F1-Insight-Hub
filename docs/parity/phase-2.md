# Phase 2 parity checklist

Each legacy telemetry feature, its equivalent in the rewrite, and the tests that prove it. Paths
are relative to the repo root (`file::test name`).

Data source: OpenF1's free historical API (2023 onwards). FastF1 was planned, but F1's timing
archive now needs an F1 TV subscription. Production telemetry is off until object storage is
configured (see `docs/runbooks/telemetry.md`); the pages then say "Telemetry isn't enabled yet".

| Legacy feature | New equivalent | Status | Proving tests |
| --- | --- | --- | --- |
| Session telemetry | OpenF1 loader and processing job writing one Parquet object per lap (Task 4), `GET /v1/telemetry/{season}/{round}/{session}/laps` (Task 5), session picker and lap table (Task 6) | done (2023+, needs storage) | `apps/worker/tests/test_telemetry_job.py::test_processes_valid_laps_and_skips_invalid`, `::test_rerun_does_not_rewrite_existing_objects`, `::test_failure_mid_session_indexes_nothing`, `apps/worker/tests/test_openf1_telemetry.py::test_lap_telemetry_slices_the_lap_and_interpolates_position`, `::test_lap_is_padded_to_its_exact_start_and_end`, `::test_paces_requests_and_retries_429`, `apps/api/tests/test_telemetry_api.py::test_laps_endpoint_marks_invalid_laps`, `::test_laps_202_while_processing`, `::test_telemetry_disabled_without_storage`, `apps/web/src/components/telemetry/lap-table.test.tsx`, `apps/web/src/lib/compare-url.test.ts` |
| Speed trace with throttle and brake overlay | Synchronised uPlot traces for speed, throttle, brake, gear and RPM (Task 7) | done | `apps/web/src/components/telemetry/trace-chart.test.tsx`, `apps/web/e2e/telemetry.spec.ts::compare two laps: synced charts, delta sign and LCP budget` |
| Driver comparison | `GET .../compare?a=&b=` aligned on distance with delta time (Tasks 2 and 5), delta chart (Task 7) | done | `packages/core-py/tests/telemetry/test_delta.py::test_full_laps_with_integration_drift_are_stretched_not_truncated`, `::test_align_pair_truncates_to_shorter_and_flags`, `apps/api/tests/test_telemetry_api.py::test_compare_returns_aligned_channels_and_delta`, `::test_invalid_lap_is_422`, `::test_parquet_decoded_once_for_concurrent_requests`, `::test_cached_compare_skips_the_database`, `apps/web/e2e/telemetry.spec.ts::compare two laps: synced charts, delta sign and LCP budget`, load check `apps/api/tests/load/telemetry_compare.py` |
| Track map | SVG track map coloured by speed, delta or driver, marker synced to the chart cursor (Task 8) | done | `apps/web/src/lib/track-geometry.test.ts`, `apps/web/src/components/telemetry/track-map.test.tsx`, `apps/web/e2e/telemetry.spec.ts` (track marker follows the cursor) |
| Sector analysis | Purple/green/yellow sector colouring and lap validity (Task 3), sector bars (Task 7) | done | `packages/core-py/tests/telemetry/test_sectors.py::test_overall_best_sector_is_purple_and_personal_green`, `::test_invalid_laps_are_excluded_from_bests`, `::test_in_and_out_laps_are_invalid`, `apps/web/src/components/telemetry/sector-bars.test.tsx` |
| Lap replay | Two-lap replay on the track map with a shared clock (Task 10) | done | `apps/web/src/hooks/use-replay-clock.test.ts`, `apps/web/e2e/replay.spec.ts::starts paused; Space toggles play; ArrowRight seeks 1 s and the gap follows`, `::says so when telemetry is not enabled`, `::plays on its own without reduced motion` |
| Pit stop analysis | `GET /v1/races/{season}/{round}/strategy`, stint timeline and pit table (Task 9) | done (uses data Phase 1 already stores; works without object storage) | `apps/api/tests/test_pit_stops_api.py::test_driver_with_zero_stops_and_open_stint_extends_to_total_laps`, `::test_wet_race_intermediate_to_slick_changes`, `::test_race_without_strategy_data`, `::test_unknown_race_is_404_problem`, `apps/web/src/components/telemetry/stint-timeline.test.tsx`, `apps/web/src/components/telemetry/pit-table.test.tsx` |

## Budgets

- Points per lap: 500 (resampled on distance).
- Compare load check (`apps/api/tests/load/telemetry_compare.py`), agreed 2026-12-01: 200
  requests with 50 in flight, p95 under 300 ms cold and 150 ms when the rendered body is cached,
  each lap's Parquet object read once. The plan's 200 *simultaneous* requests at 300/50 ms is
  below what one uvicorn process can do even for `/healthz` (p95 about 460 ms locally).
- LCP under 2.0 s on the compare page: `apps/web/e2e/telemetry.spec.ts`.

## Not in Phase 2

| Legacy feature | Status |
| --- | --- |
| Telemetry before 2023 | not available from OpenF1; the UI says so |
| Real-time (live) telemetry | needs the OpenF1 Sponsor plan |
| Race predictions | planned |
