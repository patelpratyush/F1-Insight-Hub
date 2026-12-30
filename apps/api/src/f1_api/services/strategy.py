"""On-demand tyre strategy comparison: validated, capped, cached by parameter hash."""

import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import asdict
from typing import Any

from f1_core.ids import uuid7
from f1_core.strategy import (
    Stint,
    Strategy,
    StrategyError,
    StrategyParams,
    compare_strategies,
    default_tyre_models,
    validate_strategy,
    verdict,
)
from f1_core.strategy.pit_loss import RaceLap, measure_pit_loss
from f1_core.strategy.timeline import scale_wear, strategy_timeline
from f1_core.tracks import RACE_LAPS, TRACK_PROFILES, track_profile
from f1_db.base import utcnow
from f1_db.models import (
    Circuit,
    LapRecord,
    PitStop,
    Race,
    RaceSession,
    Season,
    StrategySimulation,
)
from redis.asyncio import Redis
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.ai import Explainer
from f1_api.errors import ProblemError
from f1_api.schemas.strategy import (
    ComparisonOut,
    PitLossOut,
    SimulateIn,
    SimulationOut,
    StrategyInputs,
    TimelineIn,
    TimelineOut,
    TimelinesOut,
    TrackDefaultsOut,
    TyreOut,
)

RESULT_VERSION = 3  # part of the cache key: raise it when the numbers or wording change
MAX_SIMULATIONS = 60_000  # n x strategies per request (CPU bound)
LOCK_TTL_S = 30  # an identical request in flight is awaited at most this long
POLL_S = 0.05


def _invalid(code: str, message: str, strategy: int | None = None) -> ProblemError:
    extra: dict[str, object] = {"code": code, "message": message}
    if strategy is not None:
        extra["strategy"] = strategy
    return ProblemError(422, "Invalid strategy", message, extra=extra)


def _strategies(req: StrategyInputs) -> list[Strategy]:
    strategies = [
        Strategy([Stint(s.compound, s.laps) for s in item.stints]) for item in req.strategies
    ]
    for i, s in enumerate(strategies):
        try:
            validate_strategy(s, req.total_laps, req.wet)
        except StrategyError as e:
            raise _invalid(e.code, e.message, i) from e
    return strategies


class StrategySimulationService:
    def __init__(self, session: AsyncSession, redis: Redis, explainer: Explainer) -> None:
        self.session, self.redis, self.explainer = session, redis, explainer

    async def simulate(self, req: SimulateIn) -> SimulationOut:
        total = req.n * len(req.strategies)
        if total > MAX_SIMULATIONS:
            raise _invalid(
                "TOO_MANY_SIMULATIONS",
                f"{total} simulations requested; at most {MAX_SIMULATIONS} (n x strategies).",
            )
        strategies = _strategies(req)

        params = req.model_dump(mode="json") | {"seed": req.seed or 0}
        # Fields added later stay out of the hash at their defaults, so existing rows still match.
        for name in ("tyre_wear", "fuel_effect_s"):
            if params[name] == SimulateIn.model_fields[name].default:
                del params[name]
        params["result_version"] = RESULT_VERSION
        params_hash = hashlib.sha256(
            json.dumps(params, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if found := await self._by_hash(params_hash):
            return self._out(found, cached=True)

        lock = f"strategy:lock:{params_hash}"
        if not await self.redis.set(lock, "1", nx=True, ex=LOCK_TTL_S):
            # An identical request is computing: wait for its row instead of computing twice.
            deadline = time.monotonic() + LOCK_TTL_S
            while time.monotonic() < deadline:
                await asyncio.sleep(POLL_S)
                if found := await self._by_hash(params_hash):
                    return self._out(found, cached=True)
        try:
            result = await self._compute(req, strategies, params["seed"])
            await self.session.execute(
                insert(StrategySimulation)
                .values(
                    id=uuid7(),
                    params_hash=params_hash,
                    params_json=params,
                    result_json=result,
                    created_at=utcnow(),
                )
                .on_conflict_do_nothing(index_elements=["params_hash"])
            )
            await self.session.commit()
        finally:
            await self.redis.delete(lock)
        row = await self._by_hash(params_hash)
        assert row is not None
        return self._out(row, cached=False)

    async def get(self, sim_id: uuid.UUID) -> SimulationOut | None:
        row = await self.session.get(StrategySimulation, sim_id)
        return None if row is None else self._out(row, cached=True)

    async def _compute(
        self, req: SimulateIn, strategies: list[Strategy], seed: int
    ) -> dict[str, Any]:
        params = await self._params(req)
        # CPU bound (numpy): off the event loop.
        comparison = await asyncio.to_thread(compare_strategies, params, strategies, req.n, seed)
        context = {
            "total_laps": req.total_laps,
            "wet": req.wet,
            "pit_loss_s": req.pit_loss_s,
            "safety_car_probability": req.safety_car_probability,
            "strategies": [
                [{"compound": s.compound, "laps": s.laps} for s in item.stints]
                for item in req.strategies
            ],
        }
        explanation, source = await self.explainer.explain(comparison, context)
        return {
            "verdict": verdict(comparison, req.n),
            "comparisons": [
                ComparisonOut(
                    index=c.index,
                    name=req.strategies[c.index].name,
                    mean_time_s=c.mean_time_s,
                    p10_s=c.p10_s,
                    p90_s=c.p90_s,
                    win_prob_vs_best=c.win_prob_vs_best,
                    delta_to_best_s=c.delta_to_best_s,
                    equivalent_to_best=c.equivalent_to_best,
                ).model_dump()
                for c in comparison
            ],
            "explanation": explanation.model_dump(),
            "explanation_source": source,
        }

    async def timeline(self, req: TimelineIn) -> TimelinesOut:
        strategies = _strategies(req)
        params = await self._params(req)
        lines = [strategy_timeline(params, s, req.safety_car_lap) for s in strategies]
        return TimelinesOut(
            strategies=[
                TimelineOut(name=item.name, **asdict(line))
                for item, line in zip(req.strategies, lines, strict=True)
            ],
            tyres=[TyreOut(**asdict(t)) for t in params.tyres.values()],
        )

    async def track(self, season: int, rnd: int) -> TrackDefaultsOut | None:
        row = (
            await self.session.execute(
                select(Race.id, Race.name, Circuit.ref)
                .join(Season, Season.id == Race.season_id)
                .outerjoin(Circuit, Race.circuit_id == Circuit.id)
                .where(Season.year == season, Race.round == rnd)
            )
        ).one_or_none()
        if row is None:
            return None
        race_id, name, ref = row
        return TrackDefaultsOut(
            race_name=name,
            circuit_ref=ref,
            laps=RACE_LAPS.get(ref or ""),
            deg_severity=track_profile(ref).deg_severity,
            known=ref in TRACK_PROFILES,
            pit_loss=await self._pit_loss(ref, race_id) if ref else None,
        )

    async def _pit_loss(self, circuit_ref: str, race_id: uuid.UUID) -> PitLossOut | None:
        """From this race if it can be measured, else from the latest one here that can."""
        races = await self.session.execute(
            select(RaceSession.id, Season.year)
            .join(Race, Race.id == RaceSession.race_id)
            .join(Season, Season.id == Race.season_id)
            .join(Circuit, Circuit.id == Race.circuit_id)
            .where(
                Circuit.ref == circuit_ref,
                RaceSession.type == "R",
                exists().where(PitStop.race_session_id == RaceSession.id),
            )
            .order_by((Race.id == race_id).desc(), Race.race_date.desc())
            .limit(3)
        )
        for session_id, year in races.all():
            laps = await self.session.execute(
                select(LapRecord.driver_id, LapRecord.lap_number, LapRecord.lap_time_ms).where(
                    LapRecord.race_session_id == session_id
                )
            )
            stops = await self.session.execute(
                select(PitStop.driver_id, PitStop.lap_number).where(
                    PitStop.race_session_id == session_id
                )
            )
            found = measure_pit_loss(
                [RaceLap(str(d), n, None if ms is None else ms / 1000) for d, n, ms in laps],
                [(str(d), n) for d, n in stops],
            )
            if found:
                return PitLossOut(**asdict(found), season=year)
        return None

    async def _params(self, req: StrategyInputs) -> StrategyParams:
        tyres = default_tyre_models(track_profile(await self._circuit_ref(req)))
        return StrategyParams(
            total_laps=req.total_laps,
            pit_loss_s=req.pit_loss_s,
            safety_car_probability=req.safety_car_probability,
            wet=req.wet,
            tyres=tyres if req.tyre_wear == 1 else scale_wear(tyres, req.tyre_wear),
            fuel_effect_s=req.fuel_effect_s,
        )

    async def _circuit_ref(self, req: StrategyInputs) -> str | None:
        if req.season is None or req.round is None:
            return None
        return (
            await self.session.execute(
                select(Circuit.ref)
                .join(Race, Race.circuit_id == Circuit.id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == req.season, Race.round == req.round)
            )
        ).scalar_one_or_none()

    async def _by_hash(self, params_hash: str) -> StrategySimulation | None:
        return (
            await self.session.execute(
                select(StrategySimulation).where(StrategySimulation.params_hash == params_hash)
            )
        ).scalar_one_or_none()

    @staticmethod
    def _out(row: StrategySimulation, *, cached: bool) -> SimulationOut:
        return SimulationOut.model_validate(
            {"id": row.id, "params_hash": row.params_hash, "cached": cached, **row.result_json}
        )
