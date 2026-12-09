"""Read-only access to immutable prediction runs (created by the worker)."""

import uuid

from f1_core.ratings import REGULATION_RESETS
from f1_db.models import BacktestResult, Driver, PredictionRun, Race, Season
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.schemas.predictions import (
    BacktestSeasonOut,
    BacktestsOut,
    DriverPredictionOut,
    PredictionRunOut,
    PredictionRunSummary,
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
