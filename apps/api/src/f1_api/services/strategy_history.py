"""Tyre stints and pit stops of a race (R session), from the post-session flush."""

import uuid

from f1_db.models import Driver, LapRecord, PitStop, Race, RaceSession, Season, SessionResult, Stint
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.schemas.standings import DriverRef
from f1_api.schemas.strategy_history import DriverStrategy, PitStopOut, RaceStrategy, StintOut


class StrategyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def race(self, year: int, rnd: int) -> RaceStrategy | None:
        race_id = (
            await self.session.execute(
                select(Race.id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == year, Race.round == rnd)
            )
        ).scalar_one_or_none()
        if race_id is None:
            return None
        sid = (
            await self.session.execute(
                select(RaceSession.id).where(
                    RaceSession.race_id == race_id, RaceSession.type == "R"
                )
            )
        ).scalar_one_or_none()
        if sid is None:
            return RaceStrategy(drivers=[], total_laps=0)

        stints = (
            (
                await self.session.execute(
                    select(Stint).where(Stint.race_session_id == sid).order_by(Stint.stint_number)
                )
            )
            .scalars()
            .all()
        )
        pits = (
            (
                await self.session.execute(
                    select(PitStop)
                    .where(PitStop.race_session_id == sid)
                    .order_by(PitStop.lap_number)
                )
            )
            .scalars()
            .all()
        )
        max_lap = (
            await self.session.execute(
                select(func.max(LapRecord.lap_number)).where(LapRecord.race_session_id == sid)
            )
        ).scalar_one()
        # total_laps = the furthest lap any data reaches: laps rows, stint bounds or pit laps.
        total = max(
            [max_lap or 0]
            + [s.lap_end or s.lap_start for s in stints]
            + [p.lap_number for p in pits]
        )

        driver_ids = {s.driver_id for s in stints} | {p.driver_id for p in pits}
        drivers = {
            d.id: d
            for d in (
                await self.session.execute(select(Driver).where(Driver.id.in_(driver_ids)))
            ).scalars()
        }
        positions: dict[uuid.UUID, int | None] = dict(
            (
                await self.session.execute(
                    select(SessionResult.driver_id, SessionResult.position).where(
                        SessionResult.race_id == race_id, SessionResult.session_type == "R"
                    )
                )
            )
            .tuples()
            .all()
        )

        def order(did: uuid.UUID) -> tuple[int, str]:
            pos = positions.get(did)
            return (pos if pos is not None else 10_000, drivers[did].family_name)

        return RaceStrategy(
            total_laps=total,
            drivers=[
                DriverStrategy(
                    driver=DriverRef.of(drivers[did]),
                    stints=[
                        StintOut(
                            n=s.stint_number,
                            compound=s.compound,
                            lap_start=s.lap_start,
                            lap_end=(end := s.lap_end or total),
                            laps=end - s.lap_start + 1,
                        )
                        for s in stints
                        if s.driver_id == did
                    ],
                    pit_stops=[
                        PitStopOut(lap=p.lap_number, duration_ms=p.duration_ms)
                        for p in pits
                        if p.driver_id == did
                    ],
                )
                for did in sorted(driver_ids, key=order)
            ],
        )
