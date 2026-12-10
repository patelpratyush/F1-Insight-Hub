# Runbook: releasing a prediction model change

The prediction model is the rating engine (`packages/core-py/src/f1_core/ratings`), the race
simulation (`f1_core/race_sim`) and the track profiles (`f1_core/tracks.py`). One version,
`MODEL_VERSION` in `f1_core/race_sim/model.py`, covers all of them and is stored on every rating
snapshot and prediction run.

## 1. Bump the version

Any change that can alter an output (a constant, a formula, a profile value) needs a new
`MODEL_VERSION` (semver: patch for tuning, minor for a new input, major for a new model). Old
runs keep their version; never edit a released version's behaviour in place.

## 2. Backtest locally

    uv run python apps/worker/scripts/run_backtest.py --seasons 2014-2025 --n-sims 2000

It replays 2014-2025 walk-forward from the committed fixture
(`apps/worker/tests/data/backtest_2014_2025.parquet`, recorded from Jolpica) in a few seconds,
prints the metrics table (normal and regulation-reset seasons separately, plus each season) and
checks the gate against `baselines/backtest_baseline.json`:

- Brier score (win) may worsen by at most 2% relative, per group;
- mean rank correlation must stay at or above the stored floor, per group.

Exit code 1 means the gate failed. The `backtest` GitHub workflow runs the same command on every
PR that touches the model, the baseline or the fixture, and comments the table on the PR.

To add a finished season to the fixture (once a year), re-record it (about 15 minutes, paced for
Jolpica's limits; `--cache-dir` resumes after a failure):

    uv run python apps/worker/scripts/build_backtest_fixture.py --seasons 2014-2026 \
      --cache-dir /tmp/jolpica-cache

## 3. Update the baseline (only with PR approval)

When a change is meant to move the metrics (better, or an accepted trade-off), regenerate the
baseline in the same PR and say why in the description. A reviewer must approve the new numbers.

    uv run python apps/worker/scripts/run_backtest.py --write-baseline

The floors are set to the measured rank correlation minus 0.02.

## 4. Deploy

Merge; Railway deploys the api and worker (`alembic upgrade head` runs on the api deploy).

## 5. Publish the backtest metrics to production

The methodology page reads `GET /v1/predictions/backtests`, which serves the newest backtested
model's rows from `backtest_results`. Publish them once per model version, from a machine with
the production database URL (never commit it):

    DATABASE_URL='<prod url>' uv run python apps/worker/scripts/run_backtest.py --store

`--store` appends one row per season for the current `MODEL_VERSION`; rerunning is harmless (the
api shows the newest row per season).

## 6. Rebuild ratings

Snapshots are keyed by model version, so the new version starts with none. The worker rebuilds
ratings before each prediction (`predictions_task`), so the next scheduled run fills them in. To
do it immediately, run in a Railway shell for the worker:

    uv run python -c "import asyncio, os; from f1_db.session import make_engine, make_session_factory; \
      from f1_worker.jobs.ratings import rebuild_ratings; \
      e = make_engine(os.environ['DATABASE_URL']); \
      print(asyncio.run(rebuild_ratings(make_session_factory(e), 2026)))"

## Old runs stay reproducible

`prediction_runs` rows are immutable (a database trigger rejects UPDATE and DELETE) and store
`inputs_json`: model version, seed, number of simulations, grid and grid source, entry list,
the ratings used, rain probability, track profile and safety-car rate. With the code at that
run's model version checked out, `f1_core.race_sim.replay_run(run.inputs_json)` returns exactly
`run.output_json` (tested in `apps/worker/tests/test_predictions_job.py`).
