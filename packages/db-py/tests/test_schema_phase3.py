from datetime import date

import pytest
from f1_db.models import BacktestResult, PredictionRun, Race, RatingSnapshot, Season
from f1_db.session import make_session_factory
from sqlalchemy import delete, inspect, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine


async def test_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names >= {"rating_snapshots", "prediction_runs", "backtest_results"}


async def test_snapshot_unique_per_season_round_version_and_runs_immutable(
    engine: AsyncEngine,
) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        season = Season(year=2096)
        s.add(season)
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(2096, 3, 1)
        )
        s.add(race)
        await s.flush()
        snap = {"season_id": season.id, "after_round": 1, "model_version": "1.0.0"}
        s.add(RatingSnapshot(**snap, ratings_json={"drivers": {}, "teams": {}}))
        s.add(
            BacktestResult(
                model_version="1.0.0",
                season=2096,
                brier_win=0.04,
                brier_podium=0.1,
                rank_corr=0.6,
                n_races=20,
            )
        )
        run = PredictionRun(
            race_id=race.id,
            model_version="1.0.0",
            seed=7,
            inputs_json={"a": 1},
            output_json={"drivers": []},
        )
        s.add(run)
        await s.commit()
        run_id = run.id

        s.add(RatingSnapshot(**snap, ratings_json={}))
        with pytest.raises(IntegrityError):
            await s.commit()
        await s.rollback()

        with pytest.raises(DBAPIError, match="immutable"):
            await s.execute(update(PredictionRun).where(PredictionRun.id == run_id).values(seed=8))
        await s.rollback()
        with pytest.raises(DBAPIError, match="immutable"):
            await s.execute(delete(PredictionRun).where(PredictionRun.id == run_id))
        await s.rollback()
        got = await s.get(PredictionRun, run_id)
        assert got is not None and got.seed == 7 and got.inputs_json == {"a": 1}
