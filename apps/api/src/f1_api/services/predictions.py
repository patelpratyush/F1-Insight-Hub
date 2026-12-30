"""Read-only access to immutable prediction runs (created by the worker)."""

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import asdict
from typing import Any, Literal

from f1_core.race_sim import SimulationResult
from f1_core.race_sim.inspect import (
    EXPLAIN_SIMS,
    ModelVersionError,
    explain_run,
    matches,
    scenario_run,
    view_run,
    view_simulation,
)
from f1_core.ratings import REGULATION_RESETS
from f1_db.models import BacktestResult, Driver, PredictionRun, Race, Season
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.errors import ProblemError
from f1_api.schemas.predictions import (
    BacktestSeasonOut,
    BacktestsOut,
    DriverExplanationOut,
    DriverPredictionOut,
    ExplanationOut,
    PredictionCheckpointOut,
    PredictionRunOut,
    PredictionRunSummary,
    PredictionSimulationOut,
    SampleRaceOut,
)
from f1_api.schemas.standings import DriverRef


class PredictionsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _runs(self, year: int, rnd: int) -> Select[PredictionRun]:
        return (
            select(PredictionRun)
            .join(Race, Race.id == PredictionRun.race_id)
            .join(Season, Season.id == Race.season_id)
            .where(Season.year == year, Race.round == rnd)
            .order_by(PredictionRun.created_at.desc(), PredictionRun.id.desc())
        )

    async def latest(self, year: int, rnd: int) -> PredictionRunOut | None:
        run = (await self.session.execute(self._runs(year, rnd).limit(1))).scalar_one_or_none()
        return None if run is None else await self._out(run)

    async def by_id(self, run_id: uuid.UUID) -> PredictionRunOut | None:
        run = await self.session.get(PredictionRun, run_id)
        return None if run is None else await self._out(run)

    async def history(self, year: int, rnd: int) -> list[PredictionRunSummary]:
        runs = (await self.session.execute(self._runs(year, rnd))).scalars().all()
        return [
            PredictionRunSummary(
                id=r.id,
                model_version=r.model_version,
                created_at=r.created_at,
                grid_source=r.inputs_json["grid_source"],
            )
            for r in runs
        ]

    async def backtests(self) -> BacktestsOut | None:
        """Published metrics of the most recently backtested model: newest row per season."""
        version = (
            await self.session.execute(
                select(BacktestResult.model_version)
                .order_by(BacktestResult.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if version is None:
            return None
        rows = (
            (
                await self.session.execute(
                    select(BacktestResult)
                    .where(BacktestResult.model_version == version)
                    .order_by(BacktestResult.season, BacktestResult.created_at.desc())
                    .distinct(BacktestResult.season)
                )
            )
            .scalars()
            .all()
        )
        return BacktestsOut(
            model_version=version,
            created_at=max(r.created_at for r in rows),
            seasons=[
                BacktestSeasonOut(
                    season=r.season,
                    reset=r.season in REGULATION_RESETS,
                    brier_win=r.brier_win,
                    brier_podium=r.brier_podium,
                    rank_corr=r.rank_corr,
                    n_races=r.n_races,
                )
                for r in rows
            ],
        )

    async def _run(self, run_id: uuid.UUID) -> PredictionRun:
        run = await self.session.get(PredictionRun, run_id)
        if run is None:
            raise ProblemError(404, "Not found", f"No prediction run {run_id}")
        return run

    async def simulation(self, run_id: uuid.UUID) -> PredictionSimulationOut:
        """The published run's own races, simulated again from its stored seed and inputs."""
        run = await self._run(run_id)
        inputs = run.inputs_json
        result = await _compute(view_run, inputs)
        return _view(
            run,
            result,
            kind="published",
            seed=inputs["seed"],
            rain=inputs["rain_probability"],
            safety_car=inputs["safety_car_rate"],
            reproduced=matches(result, run.output_json["drivers"]),
        )

    async def scenario(
        self, run_id: uuid.UUID, *, n: int, seed: int, rain: float | None, safety_car: float | None
    ) -> PredictionSimulationOut:
        run = await self._run(run_id)
        inputs = run.inputs_json
        rain = inputs["rain_probability"] if rain is None else rain
        safety_car = inputs["safety_car_rate"] if safety_car is None else safety_car
        result = await _compute(
            lambda i: scenario_run(
                i, n=n, seed=seed, rain_probability=rain, safety_car_rate=safety_car
            ),
            inputs,
        )
        return _view(
            run,
            result,
            kind="scenario",
            seed=seed,
            rain=rain,
            safety_car=safety_car,
            reproduced=None,
        )

    async def explanation(self, run_id: uuid.UUID) -> ExplanationOut:
        run = await self._run(run_id)
        inputs = run.inputs_json
        rows = await _compute(explain_run, inputs)
        return ExplanationOut(
            run_id=run.id,
            model_version=run.model_version,
            n=min(EXPLAIN_SIMS, inputs["n"]),
            rain_probability=inputs["rain_probability"],
            overtaking_difficulty=inputs["track"]["overtaking_difficulty"],
            drivers=[DriverExplanationOut.model_validate(asdict(r)) for r in rows],
        )

    async def _out(self, run: PredictionRun) -> PredictionRunOut:
        year, rnd = (
            await self.session.execute(
                select(Season.year, Race.round)
                .join(Season, Season.id == Race.season_id)
                .where(Race.id == run.race_id)
            )
        ).one()
        inputs = run.inputs_json
        rows = run.output_json["drivers"]
        drivers = {
            d.ref: d
            for d in (
                await self.session.execute(
                    select(Driver).where(Driver.ref.in_([r["driver_ref"] for r in rows]))
                )
            ).scalars()
        }
        return PredictionRunOut(
            id=run.id,
            season=year,
            round=rnd,
            model_version=run.model_version,
            created_at=run.created_at,
            grid_source=inputs["grid_source"],
            drivers=[
                DriverPredictionOut(
                    driver=DriverRef.of(drivers[r["driver_ref"]]),
                    team_ref=inputs["teams"][r["driver_ref"]],
                    grid=inputs["grid"][r["driver_ref"]],
                    win_prob=r["win_prob"],
                    podium_prob=r["podium_prob"],
                    points_prob=r["points_prob"],
                    expected_position=r["expected_position"],
                    position_ci95=tuple(r["position_ci95"]),
                    dnf_prob=r["dnf_prob"],
                )
                for r in rows
            ],
        )


async def _compute[T](work: Callable[[dict[str, Any]], T], inputs: dict[str, Any]) -> T:
    """Off the event loop, and refusing runs whose model is no longer in the code."""
    try:
        return await asyncio.to_thread(work, inputs)
    except ModelVersionError as exc:
        raise ProblemError(
            409,
            "Made by an older model",
            f"This prediction was made by model {exc}, which can no longer be played back",
        ) from exc


def _view(
    run: PredictionRun,
    result: SimulationResult,
    *,
    kind: Literal["published", "scenario"],
    seed: int,
    rain: float,
    safety_car: float,
    reproduced: bool | None,
) -> PredictionSimulationOut:
    view = view_simulation(result)
    return PredictionSimulationOut(
        run_id=run.id,
        kind=kind,
        model_version=run.model_version,
        n=view.n,
        seed=seed,
        rain_probability=rain,
        safety_car_rate=safety_car,
        reproduced=reproduced,
        drivers=view.drivers,
        checkpoints=[PredictionCheckpointOut.model_validate(asdict(c)) for c in view.checkpoints],
        samples=[SampleRaceOut.model_validate(asdict(r)) for r in view.samples],
    )
