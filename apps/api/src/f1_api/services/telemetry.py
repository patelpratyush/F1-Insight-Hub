"""Serve processed lap telemetry (Parquet in object storage, indexed in Postgres)."""

import asyncio
import re
import uuid
from dataclasses import asdict, dataclass
from typing import cast

import numpy as np
import structlog
from f1_core.circuits import circuit_setting
from f1_core.telemetry.circuit import MAX_LAPS, MIN_LAPS, Circuit, build_circuit, place_lap
from f1_core.telemetry.corners import CornerLap, compare_corners
from f1_core.telemetry.delta import align_pair
from f1_core.telemetry.parquet import read_columns
from f1_core.telemetry.quality import summarize_quality
from f1_core.telemetry.resample import ResampledLap
from f1_core.telemetry.sectors import LapSummary, color_sectors
from f1_core.telemetry.turns import number_corners, official_turns
from f1_db.models import (
    Circuit as CircuitRow,
)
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
    CircuitSettingOut,
    CompareOut,
    CornerCompareOut,
    CornerLapOut,
    CornersOut,
    LapOut,
    PathOut,
    TelemetrySessionOut,
    TelemetryStatusName,
    TrackCornerOut,
    TrackLineOut,
    TrackOut,
    TurnOut,
)

LAP_REF = re.compile(r"^([a-z0-9_]{2,40}):([1-9][0-9]{0,2})$")
TELEMETRY_TYPES = ("R", "Q", "SPRINT", "SQ")
MISSING = (
    "OpenF1, where our lap data comes from, has no complete lap data for this session. "
    "We check again once a month, until a year after the session."
)
FAILED = "Something went wrong on our side while preparing this session's laps."

log = structlog.get_logger()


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
        self,
        session: AsyncSession,
        store: ObjectStore | None,
        cache: AsyncLRU[ResampledLap],
        circuits: AsyncLRU[Circuit],
    ) -> None:
        if store is None:
            raise ProblemError(503, "Telemetry unavailable", "Telemetry is not enabled yet")
        self.session, self.store, self.cache, self.circuits = session, store, cache, circuits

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
                telemetry_status=cast(TelemetryStatusName, status or "pending"),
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
            log.warning("telemetry_failed_session_asked_for", session=str(sid), error=error)
            raise ProblemError(404, "Telemetry unavailable", FAILED)
        if status == "missing":
            raise ProblemError(404, "No lap data for this session", MISSING)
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
        return await self._read(idx.object_key, idx.lap_time_ms, idx.quality)

    async def _read(self, key: str, lap_time: int | None, quality: str) -> ResampledLap:
        store = self.store

        async def load() -> ResampledLap:
            col = read_columns(await store.aget_bytes(key))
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
                z=col.get("z"),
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

    async def _circuit(self, sid: uuid.UUID) -> Circuit:
        async def load() -> Circuit:
            rows = (
                await self.session.execute(
                    select(TelemetryIndex)
                    .where(TelemetryIndex.race_session_id == sid)
                    .order_by(TelemetryIndex.quality.desc(), TelemetryIndex.lap_time_ms)
                    .limit(MAX_LAPS)
                )
            ).scalars()
            gate = asyncio.Semaphore(8)

            async def read(idx: TelemetryIndex) -> ResampledLap:
                async with gate:
                    return await self._read(idx.object_key, idx.lap_time_ms, idx.quality)

            laps = await asyncio.gather(*(read(idx) for idx in rows))
            try:
                return await asyncio.to_thread(build_circuit, laps)
            except ValueError as exc:
                raise ProblemError(
                    404,
                    "Circuit unavailable",
                    f"This session needs at least {MIN_LAPS} complete laps with positions",
                ) from exc

        return await self.circuits.get(str(sid), load)

    async def _circuit_ref(self, sid: uuid.UUID) -> str | None:
        return (
            await self.session.execute(
                select(CircuitRow.ref)
                .join(Race, Race.circuit_id == CircuitRow.id)
                .join(RaceSession, RaceSession.race_id == Race.id)
                .where(RaceSession.id == sid)
            )
        ).scalar_one_or_none()

    async def _sector_ends(self, sid: uuid.UUID, circuit: Circuit) -> list[float]:
        """Where sector times put the two intermediate lines: the median over the quickest laps."""
        rows = (
            await self.session.execute(
                select(TelemetryIndex, LapRecord.s1_ms, LapRecord.s2_ms)
                .join(
                    LapRecord,
                    (LapRecord.race_session_id == TelemetryIndex.race_session_id)
                    & (LapRecord.driver_id == TelemetryIndex.driver_id)
                    & (LapRecord.lap_number == TelemetryIndex.lap_number),
                )
                .where(
                    TelemetryIndex.race_session_id == sid,
                    TelemetryIndex.quality == "good",
                    LapRecord.s1_ms.is_not(None),
                    LapRecord.s2_ms.is_not(None),
                )
                .order_by(TelemetryIndex.lap_time_ms)
                .limit(15)
            )
        ).all()
        found = []
        for idx, s1, s2 in rows:
            path = place_lap(
                circuit, await self._read(idx.object_key, idx.lap_time_ms, idx.quality)
            )
            if s1 is not None and s2 is not None and path.complete and path.start_ok:
                at = np.array([s1, s1 + s2]) / 1000
                found.append(np.interp(at, path.time_s, path.progress_m))
        return _r(np.median(found, axis=0)) if found else []

    async def circuit(self, sid: uuid.UUID) -> TrackLineOut:
        c = await self._circuit(sid)
        ref = await self._circuit_ref(sid)
        turns = official_turns(ref, c.length_m)
        setting = circuit_setting(ref)
        numbered = number_corners(c.corners, turns, c.length_m)
        return TrackLineOut(
            length_m=round(c.length_m, 1),
            step_m=c.step_m,
            x=_r(c.x_m),
            y=_r(c.y_m),
            z=None if c.z_m is None else _r(c.z_m),
            corners=[
                TrackCornerOut(**asdict(k), turns=t)
                for k, t in zip(c.corners, numbered, strict=True)
            ],
            turns=[TurnOut(number=t.number, at_m=round(t.at_m, 1)) for t in turns],
            setting=None if setting is None else CircuitSettingOut(**asdict(setting)),
            sectors_m=await self._sector_ends(sid, c),
            laps_used=c.laps_used,
            spread_m=round(c.spread_m, 2),
        )

    async def path(self, sid: uuid.UUID, ref: str, n: int) -> PathOut:
        lap = await self._lap(sid, ref, n)
        placed = place_lap(await self._circuit(sid), lap)
        return PathOut(
            time_s=_r(placed.time_s),
            progress_m=_r(placed.progress_m),
            lateral_m=_r(placed.lateral_m),
            complete=placed.complete,
            start_ok=placed.start_ok,
            start_offset_m=round(placed.start_offset_m, 1),
        )

    async def corners(self, sid: uuid.UUID, a: tuple[str, int], b: tuple[str, int]) -> CornersOut:
        lap_a, lap_b = await self._lap(sid, *a), await self._lap(sid, *b)
        circuit = await self._circuit(sid)
        codes = dict(
            (
                await self.session.execute(
                    select(Driver.ref, Driver.code).where(Driver.ref.in_({a[0], b[0]}))
                )
            )
            .tuples()
            .all()
        )

        def name(lap: tuple[str, int]) -> str:
            code = codes.get(lap[0]) or lap[0]
            return code if a[0] != b[0] else f"{code} lap {lap[1]}"

        def out(lap: CornerLap) -> CornerLapOut:
            return CornerLapOut(**asdict(lap))

        turns = official_turns(await self._circuit_ref(sid), circuit.length_m)
        numbered = dict(
            zip(
                (c.number for c in circuit.corners),
                number_corners(circuit.corners, turns, circuit.length_m),
                strict=True,
            )
        )
        rows = compare_corners(
            circuit,
            lap_a,
            place_lap(circuit, lap_a),
            lap_b,
            place_lap(circuit, lap_b),
            (name(a), name(b)),
        )
        return CornersOut(
            corners=[
                CornerCompareOut(
                    numbers=[c.number for c in r.corners],
                    turns=sorted({t for c in r.corners for t in numbered[c.number]}),
                    apex_m=r.corners[0].apex_m,
                    start_m=r.zone_start_m,
                    end_m=r.zone_end_m,
                    a=out(r.a),
                    b=out(r.b),
                    delta_s=round(r.delta_s, 3),
                    reliable=r.reliable,
                    notes=list(r.notes),
                )
                for r in rows
            ]
        )

    async def track(self, sid: uuid.UUID, ref: str, n: int) -> TrackOut:
        lap = await self._lap(sid, ref, n)
        return TrackOut(x=_r(lap.x), y=_r(lap.y))
