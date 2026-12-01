"""Serve processed lap telemetry (Parquet in object storage, indexed in Postgres)."""

import io
import re
import uuid
from dataclasses import dataclass

import numpy as np
import pyarrow.parquet as pq
from f1_core.telemetry.delta import align_pair
from f1_core.telemetry.quality import summarize_quality
from f1_core.telemetry.resample import ResampledLap
from f1_core.telemetry.sectors import LapSummary, color_sectors
from f1_db.models import (
    Driver,
    LapRecord,
    PitStop,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_db.storage import ObjectStore
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.cache import AsyncLRU
from f1_api.errors import ProblemError
from f1_api.schemas.standings import DriverRef
from f1_api.schemas.telemetry import (
    ChannelsOut,
    CompareOut,
    LapOut,
    TelemetrySessionOut,
    TrackOut,
)

LAP_REF = re.compile(r"^([a-z0-9_]{2,40}):([1-9][0-9]{0,2})$")
TELEMETRY_TYPES = ("R", "Q", "SPRINT", "SQ")


def parse_lap_ref(raw: str, name: str) -> tuple[str, int]:
    m = LAP_REF.match(raw)
    if m is None:
        raise ProblemError(422, "Validation error", f"{name} must look like driver_ref:lap")
    return m.group(1), int(m.group(2))


def _r(values: np.ndarray) -> list[float]:
    out: list[float] = np.round(values.astype(np.float64), 3).tolist()
    return out


@dataclass(frozen=True)
class SessionRef:
    id: uuid.UUID
    status: str


class TelemetryService:
    def __init__(
        self, session: AsyncSession, store: ObjectStore | None, cache: AsyncLRU[ResampledLap]
    ) -> None:
        if store is None:
            raise ProblemError(503, "Telemetry unavailable", "Telemetry is not enabled yet")
        self.session, self.store, self.cache = session, store, cache

    async def sessions(self, year: int) -> list[TelemetrySessionOut]:
        rows = await self.session.execute(
            select(RaceSession, Race.round, Race.name, TelemetryStatus.status)
            .join(Race, Race.id == RaceSession.race_id)
            .join(Season, Season.id == Race.season_id)
            .outerjoin(TelemetryStatus, TelemetryStatus.race_session_id == RaceSession.id)
            .where(
                Season.year == year,
                RaceSession.status == "finished",
                RaceSession.type.in_(TELEMETRY_TYPES),
            )
            .order_by(RaceSession.starts_at)
        )
        return [
            TelemetrySessionOut(
                season=year,
                round=rnd,
                race_name=name,
                type=rs.type,
                starts_at=rs.starts_at,
                telemetry_status=status or "pending",
            )
            for rs, rnd, name, status in rows.all()
        ]

    async def session_ref(self, year: int, rnd: int, stype: str) -> SessionRef:
        row = (
            await self.session.execute(
                select(RaceSession.id, TelemetryStatus.status, TelemetryStatus.error)
                .join(Race, Race.id == RaceSession.race_id)
                .join(Season, Season.id == Race.season_id)
                .outerjoin(TelemetryStatus, TelemetryStatus.race_session_id == RaceSession.id)
                .where(Season.year == year, Race.round == rnd, RaceSession.type == stype)
            )
        ).one_or_none()
        if row is None:
            raise ProblemError(404, "Not found", f"No {stype} session for {year} round {rnd}")
        sid, status, error = row
        if status == "failed":
            raise ProblemError(404, "Telemetry unavailable", error or "Processing failed")
        return SessionRef(id=sid, status=status or "pending")

    async def laps(self, sid: uuid.UUID) -> list[LapOut]:
        rows = (
            await self.session.execute(
                select(LapRecord, Driver, TelemetryIndex.id)
                .join(Driver, Driver.id == LapRecord.driver_id)
                .outerjoin(
                    TelemetryIndex,
                    (TelemetryIndex.race_session_id == LapRecord.race_session_id)
                    & (TelemetryIndex.driver_id == LapRecord.driver_id)
                    & (TelemetryIndex.lap_number == LapRecord.lap_number),
                )
                .where(LapRecord.race_session_id == sid)
                .order_by(Driver.family_name, LapRecord.lap_number)
            )
        ).all()
        pits = set(
            (
                await self.session.execute(
                    select(PitStop.driver_id, PitStop.lap_number).where(
                        PitStop.race_session_id == sid
                    )
                )
            )
            .tuples()
            .all()
        )
        # Only laps with processed telemetry were valid at ingestion; colour with that rule.
        summaries = [
            LapSummary(
                driver_ref=d.ref,
                lap_number=lap.lap_number,
                lap_time_ms=lap.lap_time_ms,
                s1_ms=lap.s1_ms,
                s2_ms=lap.s2_ms,
                s3_ms=lap.s3_ms,
                is_pit_in=(d.id, lap.lap_number) in pits,
                is_pit_out=lap.is_pit_out,
                deleted=idx is None,
                compound=lap.compound,
            )
            for lap, d, idx in rows
        ]
        colors = color_sectors(summaries)
        return [
            LapOut(
                driver=DriverRef.of(d),
                lap_number=s.lap_number,
                lap_time_ms=s.lap_time_ms,
                sectors_ms=list(s.sectors_ms),
                sector_colors=list(colors[(d.ref, s.lap_number)]),
                valid=idx is not None,
                compound=s.compound,
                pit_in=s.is_pit_in,
                pit_out=s.is_pit_out,
            )
            for (_, d, idx), s in zip(rows, summaries, strict=True)
        ]

    async def _lap(self, sid: uuid.UUID, ref: str, n: int) -> ResampledLap:
        idx = (
            await self.session.execute(
                select(TelemetryIndex)
                .join(Driver, Driver.id == TelemetryIndex.driver_id)
                .where(
                    TelemetryIndex.race_session_id == sid,
                    Driver.ref == ref,
                    TelemetryIndex.lap_number == n,
                )
            )
        ).scalar_one_or_none()
        if idx is None:
            rec = (
                await self.session.execute(
                    select(LapRecord)
                    .join(Driver, Driver.id == LapRecord.driver_id)
                    .where(
                        LapRecord.race_session_id == sid,
                        Driver.ref == ref,
                        LapRecord.lap_number == n,
                    )
                )
            ).scalar_one_or_none()
            if rec is not None and (rec.is_pit_out or rec.lap_time_ms is None):
                raise ProblemError(422, "Invalid lap", f"{ref}:{n} is an in/out or untimed lap")
            raise ProblemError(404, "Not found", f"No telemetry for {ref}:{n}")
        key, lap_time, quality = idx.object_key, idx.lap_time_ms, idx.quality
        store = self.store

        async def load() -> ResampledLap:
            t = pq.read_table(io.BytesIO(await store.aget_bytes(key)))
            col = {name: t.column(name).to_numpy() for name in t.column_names}
            return ResampledLap(
                distance_m=col["distance_m"],
                time_s=col["time_s"],
                speed_kph=col["speed_kph"],
                throttle_pct=col["throttle_pct"],
                brake=col["brake"].astype(bool),
                gear=col["gear"].astype(np.int64),
                rpm=col["rpm"],
                x=col["x"],
                y=col["y"],
                lap_time_ms=lap_time,
                quality="degraded" if quality == "degraded" else "good",
            )

        return await self.cache.get(key, load)

    async def compare(self, sid: uuid.UUID, a: tuple[str, int], b: tuple[str, int]) -> CompareOut:
        lap_a, lap_b = await self._lap(sid, *a), await self._lap(sid, *b)
        aa, bb, truncated = align_pair(lap_a, lap_b)
        grid = aa.distance_m

        def channels(lap: ResampledLap) -> ChannelsOut:
            def on(v: np.ndarray) -> np.ndarray:
                out: np.ndarray = np.interp(grid, lap.distance_m, v.astype(np.float64))
                return out

            return ChannelsOut(
                time_s=_r(on(lap.time_s)),
                speed_kph=_r(on(lap.speed_kph)),
                throttle_pct=_r(on(lap.throttle_pct)),
                brake=(on(lap.brake) >= 0.5).tolist(),
                gear=np.rint(on(lap.gear)).astype(np.int64).tolist(),
                rpm=_r(on(lap.rpm)),
            )

        # time_b - time_a on the shared grid (as f1_core delta_time), so lengths always match.
        delta = np.interp(grid, bb.distance_m, bb.time_s) - np.interp(
            grid, aa.distance_m, aa.time_s
        )
        return CompareOut(
            distance_m=_r(grid),
            a=channels(aa),
            b=channels(bb),
            delta_s=_r(delta),
            truncated=truncated,
            quality=summarize_quality([lap_a, lap_b]),
        )

    async def track(self, sid: uuid.UUID, ref: str, n: int) -> TrackOut:
        lap = await self._lap(sid, ref, n)
        return TrackOut(x=_r(lap.x), y=_r(lap.y))
