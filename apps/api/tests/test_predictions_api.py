import uuid
from datetime import UTC, datetime

import pytest
from f1_core.race_sim import NEUTRAL_TRACK, RaceContext, replay_run, run_inputs
from f1_core.ratings import Rating, Ratings
from f1_db.models import BacktestResult, PredictionRun, Race, Season
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from seed import YEAR, seed_season
from sqlalchemy import select, text


def ctx(grid: dict[str, int]) -> RaceContext:
    return RaceContext(
        grid=grid,
        teams={"steady": "alpha", "swapper": "beta", "dnfer": "beta"},
        ratings=Ratings(
            drivers={"steady": Rating(0.5, 0.3, 20), "swapper": Rating(0.2, 0.3, 20)},
            teams={"alpha": Rating(0.3, 0.3, 20), "beta": Rating(0.0, 0.3, 20)},
        ),
        rain_probability=0.2,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.5,
    )


@pytest.fixture
async def runs(pg_url: str) -> dict[str, uuid.UUID]:
    """Two runs for round 3: an early predicted-grid run, then one after qualifying."""
    await seed_season(pg_url)
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        race_id = (
            await s.execute(
                select(Race.id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == YEAR, Race.round == 3)
            )
        ).scalar_one()
        made: dict[str, uuid.UUID] = {}
        for name, grid, source, day in (
            ("early", {"steady": 1, "swapper": 2, "dnfer": 3}, "predicted", 11),
            ("late", {"swapper": 1, "steady": 2, "dnfer": 3}, "official", 15),
        ):
            inputs = run_inputs(ctx(grid), n=1000, seed=day, grid_source=source)  # type: ignore[arg-type]
            run = PredictionRun(
                race_id=race_id,
                model_version="1.0.0",
                seed=day,
                inputs_json=inputs,
                output_json=replay_run(inputs),
                created_at=datetime(YEAR, 3, day, tzinfo=UTC),
            )
            s.add(run)
            await s.flush()
            made[name] = run.id
        await s.commit()
    await engine.dispose()
    return made


async def test_latest_run_with_probabilities_summing_to_one(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    r = await client.get(f"/v1/predictions/{YEAR}/3")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(runs["late"])
    assert (body["season"], body["round"]) == (YEAR, 3)
    assert body["model_version"] == "1.0.0" and body["grid_source"] == "official"
    assert body["created_at"].startswith(f"{YEAR}-03-15")
    drivers = body["drivers"]
    assert [d["driver"]["ref"] for d in drivers] == ["swapper", "steady", "dnfer"]
    assert [d["grid"] for d in drivers] == [1, 2, 3]
    assert drivers[0]["team_ref"] == "beta" and drivers[0]["driver"]["family_name"] == "Swap"
    assert abs(sum(d["win_prob"] for d in drivers) - 1.0) < 1e-6
    lo, hi = drivers[0]["position_ci95"]
    assert 1 <= lo <= hi <= 3


async def test_history_newest_first_and_run_by_id(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    history = (await client.get(f"/v1/predictions/{YEAR}/3/history")).json()
    assert [h["id"] for h in history] == [str(runs["late"]), str(runs["early"])]
    assert history[1]["grid_source"] == "predicted"
    r = await client.get(f"/v1/predictions/runs/{runs['early']}")
    assert r.status_code == 200
    assert r.json()["grid_source"] == "predicted"
    assert "immutable" in r.headers["cache-control"]


async def test_backtests_latest_model_per_season_with_reset_flag(
    client: AsyncClient, pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        await s.execute(text("truncate backtest_results"))
        await s.commit()
    assert (await client.get("/v1/predictions/backtests")).status_code == 404

    def row(version: str, season: int, brier: float, day: int) -> BacktestResult:
        return BacktestResult(
            model_version=version,
            season=season,
            brier_win=brier,
            brier_podium=0.1,
            rank_corr=0.5,
            n_races=20,
            created_at=datetime(2026, 1, day, tzinfo=UTC),
        )

    async with make_session_factory(engine)() as s:
        s.add_all(
            [
                row("0.9.0", 2021, 0.09, 1),
                row("1.0.0", 2021, 0.05, 2),
                row("1.0.0", 2022, 0.04, 2),
                row("1.0.0", 2022, 0.03, 3),  # re-run: newest row per season wins
            ]
        )
        await s.commit()
    await engine.dispose()
    body = (await client.get("/v1/predictions/backtests")).json()
    assert body["model_version"] == "1.0.0"
    assert [(x["season"], x["reset"], x["brier_win"]) for x in body["seasons"]] == [
        (2021, False, 0.05),
        (2022, True, 0.03),
    ]


async def test_missing_run_is_a_404_problem(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    for url in (
        f"/v1/predictions/{YEAR}/1",
        f"/v1/predictions/{YEAR}/30",
        f"/v1/predictions/runs/{uuid.uuid4()}",
    ):
        r = await client.get(url)
        assert r.status_code == 404, url
        assert r.headers["content-type"] == "application/problem+json"
    assert (await client.get(f"/v1/predictions/{YEAR}/1/history")).json() == []


async def test_simulation_replays_the_published_run(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    published = (await client.get(f"/v1/predictions/runs/{runs['late']}")).json()["drivers"]
    r = await client.get(f"/v1/predictions/runs/{runs['late']}/simulation")
    assert r.status_code == 200
    body = r.json()
    assert (body["kind"], body["n"], body["seed"]) == ("published", 1000, 15)
    assert body["reproduced"] is True
    last = body["checkpoints"][-1]
    wins = {ref: last["finishes"][i][0] / 1000 for i, ref in enumerate(body["drivers"])}
    assert wins == {d["driver"]["ref"]: pytest.approx(d["win_prob"]) for d in published}
    assert len(body["samples"]) == 60
    assert r.headers["cache-control"].endswith("immutable")


async def test_scenario_is_seeded_bounded_and_never_called_published(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    url = f"/v1/predictions/runs/{runs['late']}/scenario"
    body = (await client.get(url, params={"n": 500, "seed": 4, "rain": 1})).json()
    assert (body["kind"], body["n"], body["rain_probability"]) == ("scenario", 500, 1)
    assert body["safety_car_rate"] == 0.5 and body["reproduced"] is None
    dry = (await client.get(url, params={"n": 500, "seed": 4, "rain": 0})).json()
    assert dry["checkpoints"] != body["checkpoints"]
    for bad in ({"n": 10_001}, {"n": 99}, {"rain": 1.1}, {"safety_car": -1}, {"seed": -1}):
        assert (await client.get(url, params=bad)).status_code == 422


async def test_explanation_adds_up(client: AsyncClient, runs: dict[str, uuid.UUID]) -> None:
    body = (await client.get(f"/v1/predictions/runs/{runs['late']}/explanation")).json()
    assert len(body["drivers"]) == 3
    for d in body["drivers"]:
        assert d["team"] + d["driver"] + d["grid"] == pytest.approx(d["pace"])


async def test_runs_from_an_older_model_are_refused(
    client: AsyncClient, runs: dict[str, uuid.UUID], pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        run = await s.get(PredictionRun, runs["late"])
        assert run is not None
        old = PredictionRun(
            race_id=run.race_id,
            model_version="0.9.0",
            seed=1,
            inputs_json={**run.inputs_json, "model_version": "0.9.0"},
            output_json=run.output_json,
        )
        s.add(old)
        await s.commit()
        old_id = old.id
    await engine.dispose()
    for what in ("simulation", "scenario", "explanation"):
        r = await client.get(f"/v1/predictions/runs/{old_id}/{what}")
        assert r.status_code == 409 and "0.9.0" in r.json()["detail"]
        assert (await client.get(f"/v1/predictions/runs/{uuid.uuid4()}/{what}")).status_code == 404
