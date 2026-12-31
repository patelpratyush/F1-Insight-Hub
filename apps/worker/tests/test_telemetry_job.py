import asyncio
import importlib.util
import io
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import numpy as np
import pyarrow.parquet as pq
import pytest
from f1_core.telemetry.resample import RawLap, resample_lap
from f1_core.telemetry.sectors import LapSummary
from f1_db.base import utcnow
from f1_db.models import (
    Driver,
    LapRecord,
    PitStop,
    Race,
    RaceSession,
    Season,
    SessionResult,
    Stint,
    Team,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_worker.jobs.session_rows import IncompleteAnswerError, check_complete
from f1_worker.jobs.telemetry import (
    COLUMNS,
    process_session_telemetry,
    sessions_needing_telemetry,
    to_parquet,
)
from f1_worker.sources.openf1_telemetry import Traffic, UnsupportedSessionError
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

YEAR = 2024


def make_raw(seconds: float = 90.0, n: int = 900) -> RawLap:
    t = np.linspace(0, seconds, n)
    return RawLap(
        t_s=t,
        speed_kph=np.full(n, 200.0),
        throttle_pct=np.full(n, 90.0),
        brake=np.zeros(n, dtype=bool),
        gear=np.full(n, 7, dtype=np.int64),
        rpm=np.full(n, 11000.0),
        x=np.cos(t),
        y=np.sin(t),
        lap_time_ms=int(seconds * 1000),
    )


def lap(n: int, **kw: object) -> LapSummary:
    base: dict[str, object] = dict(
        driver_ref="1",
        lap_number=n,
        lap_time_ms=90_000,
        s1_ms=30_000,
        s2_ms=30_000,
        s3_ms=30_000,
        is_pit_in=False,
        is_pit_out=False,
        deleted=False,
        compound="SOFT",
    )
    base.update(kw)
    return LapSummary(**base)  # type: ignore[arg-type]


class FakeSessionData:
    def __init__(self, laps: list[LapSummary], telemetry: dict[tuple[str, int], RawLap]) -> None:
        self._laps, self._tel = laps, telemetry
        self.traffic = Traffic()
        self.records: dict[str, list[dict[str, Any]]] = {"laps": [], "pit": [], "stints": []}

    async def drivers(self) -> AsyncIterator[set[str]]:
        for driver in sorted({lap.driver_ref for lap in self._laps}):
            yield {driver}

    def entries(self) -> list[dict[str, object]]:
        return []

    def laps(self) -> list[LapSummary]:
        return self._laps

    def lap_telemetry(self, driver_key: str, lap_number: int) -> RawLap | None:
        return self._tel.get((driver_key, lap_number))


class FakeLoader:
    def __init__(self, data: FakeSessionData | Exception, check: object = None) -> None:
        self.data, self.check, self.calls = data, check, 0

    async def load(
        self, year: int, rnd: int, session_type: str, starts_at: datetime, key: int | None
    ) -> FakeSessionData:
        self.calls += 1
        if callable(self.check):
            await self.check()
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class MemoryStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.put_count = 0

    async def alist_prefix(self, prefix: str) -> list[str]:
        return [k for k in self.objects if k.startswith(prefix)]

    async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.put_count += 1
        self.objects[key] = data


VALID_THREE = [lap(1), lap(2, is_pit_out=True), lap(3, deleted=True)]
TEL = {("1", 1): make_raw(), ("1", 2): make_raw(95), ("1", 3): make_raw(89)}


@pytest.fixture
async def race_session_id(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with session_factory() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        season = Season(year=YEAR)
        team = Team(ref="red_bull", name="Red Bull")
        driver = Driver(
            ref="max_verstappen", code="VER", given_name="Max", family_name="Verstappen", number=1
        )
        s.add_all([season, team, driver])
        await s.flush()
        race = Race(
            season_id=season.id, round=5, name="GP", circuit_name="C", race_date=date(YEAR, 5, 5)
        )
        s.add(race)
        await s.flush()
        s.add(
            SessionResult(
                race_id=race.id,
                session_type="R",
                driver_id=driver.id,
                team_id=team.id,
                position=1,
                status="Finished",
            )
        )
        rs = RaceSession(
            race_id=race.id,
            type="R",
            status="finished",
            starts_at=datetime(YEAR, 5, 5, 14, tzinfo=UTC),
        )
        s.add(rs)
        await s.commit()
        return rs.id


async def _status(sf: async_sessionmaker[AsyncSession], rsid: uuid.UUID) -> TelemetryStatus:
    async with sf() as s:
        st = await s.get(TelemetryStatus, rsid)
        assert st is not None
        return st


async def test_processes_valid_laps_and_skips_invalid(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    store = MemoryStore()
    n = await process_session_telemetry(
        session_factory, store, FakeLoader(FakeSessionData(VALID_THREE, TEL)), race_session_id
    )
    assert n == 1
    key = f"telemetry/{YEAR}/5/R/max_verstappen/1.v3.parquet"
    assert list(store.objects) == [key]
    table = pq.read_table(io.BytesIO(store.objects[key]))
    assert table.column_names == list(COLUMNS) and table.num_rows == 500
    async with session_factory() as s:
        idx = (await s.execute(select(TelemetryIndex))).scalar_one()
        laps = (await s.execute(select(func.count()).select_from(LapRecord))).scalar_one()
    assert (idx.lap_number, idx.object_key, idx.points, idx.quality) == (1, key, 500, "good")
    assert laps == 3  # every lap is recorded, valid or not
    assert (await _status(session_factory, race_session_id)).status == "ready"


def test_elevation_is_stored_when_the_source_has_it() -> None:
    raw = replace(make_raw(), z=np.linspace(0, 50, 900))
    table = pq.read_table(io.BytesIO(to_parquet(resample_lap(raw, 500))))
    assert table.column_names == [*COLUMNS, "z"]
    assert table.column("z").to_pylist()[-1] == pytest.approx(50)


async def test_rerun_does_not_rewrite_existing_objects(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    store = MemoryStore()
    loader = FakeLoader(FakeSessionData(VALID_THREE, TEL))
    await process_session_telemetry(session_factory, store, loader, race_session_id)
    await process_session_telemetry(session_factory, store, loader, race_session_id)
    assert store.put_count == 1
    async with session_factory() as s:
        assert (await s.execute(select(func.count()).select_from(TelemetryIndex))).scalar_one() == 1


async def test_loader_failure_sets_failed_and_indexes_nothing(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    store = MemoryStore()
    with pytest.raises(ConnectionError):
        await process_session_telemetry(
            session_factory, store, FakeLoader(ConnectionError("timing down")), race_session_id
        )
    st = await _status(session_factory, race_session_id)
    assert st.status == "failed" and st.error is not None and "timing down" in st.error
    async with session_factory() as s:
        assert (await s.execute(select(func.count()).select_from(TelemetryIndex))).scalar_one() == 0
    assert store.objects == {}


async def test_failure_mid_session_indexes_nothing(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    class Boom(FakeSessionData):
        def lap_telemetry(self, driver_key: str, lap_number: int) -> RawLap | None:
            if lap_number == 2:
                raise RuntimeError("corrupt lap")
            return make_raw()

    laps = [lap(1), lap(2)]
    with pytest.raises(RuntimeError):
        await process_session_telemetry(
            session_factory, MemoryStore(), FakeLoader(Boom(laps, {})), race_session_id
        )
    async with session_factory() as s:
        assert (await s.execute(select(func.count()).select_from(TelemetryIndex))).scalar_one() == 0
    assert (await _status(session_factory, race_session_id)).status == "failed"


async def test_missing_telemetry_for_a_lap_is_skipped_not_fatal(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    laps = [lap(1), lap(4)]
    n = await process_session_telemetry(
        session_factory, MemoryStore(), FakeLoader(FakeSessionData(laps, TEL)), race_session_id
    )
    assert n == 1 and (await _status(session_factory, race_session_id)).status == "ready"


async def test_status_is_processing_during_run(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    seen: list[str] = []

    async def check() -> None:
        seen.append((await _status(session_factory, race_session_id)).status)

    loader = FakeLoader(FakeSessionData(VALID_THREE, TEL), check=check)
    await process_session_telemetry(session_factory, MemoryStore(), loader, race_session_id)
    assert seen == ["processing"]


async def test_unsupported_year_fails_with_message(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    loader = FakeLoader(UnsupportedSessionError("Telemetry unavailable before 2023"))
    with pytest.raises(UnsupportedSessionError):
        await process_session_telemetry(session_factory, MemoryStore(), loader, race_session_id)
    st = await _status(session_factory, race_session_id)
    assert st.status == "failed" and st.error == "Telemetry unavailable before 2023"


async def test_sessions_needing_telemetry(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    assert await sessions_needing_telemetry(session_factory, limit=3) == [race_session_id]
    await process_session_telemetry(
        session_factory,
        MemoryStore(),
        FakeLoader(FakeSessionData(VALID_THREE, TEL)),
        race_session_id,
    )
    assert await sessions_needing_telemetry(session_factory, limit=3) == []


async def test_stops_and_tyres_are_kept_and_an_unusable_lap_costs_only_itself(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    parked = replace(make_raw(), speed_kph=np.zeros(900))
    data = FakeSessionData([lap(1), lap(4)], {("1", 1): make_raw(), ("1", 4): parked})
    data.records = {
        "laps": [{"driver_number": 1, "lap_number": 4}],
        "pit": [{"driver_number": 1, "lap_number": 4, "pit_duration": 22.5}],
        "stints": [
            {"driver_number": 1, "stint_number": 1, "compound": "SOFT", "lap_start": 1},
            {"driver_number": 99, "stint_number": 1, "compound": "HARD", "lap_start": 1},
        ],
    }
    args = (session_factory, MemoryStore(), FakeLoader(data), race_session_id)
    assert await process_session_telemetry(*args) == 1
    async with session_factory() as s:
        laps = (await s.scalars(select(LapRecord.lap_number).order_by(LapRecord.lap_number))).all()
        stops = (await s.execute(select(PitStop.lap_number, PitStop.duration_ms))).all()
        tyres = (await s.execute(select(Stint.compound, Stint.lap_end))).all()
    assert list(laps) == [1, 4]
    assert [tuple(r) for r in stops] == [(4, 22500)] and [tuple(r) for r in tyres] == [
        ("SOFT", None)
    ]


async def test_files_are_written_side_by_side_and_a_lap_listed_twice_counts_once(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    class SlowStore(MemoryStore):
        busy = most = 0

        async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None:
            self.busy += 1
            self.most = max(self.most, self.busy)
            await asyncio.sleep(0.01)
            self.busy -= 1
            await super().aput_bytes(key, data, content_type)

    laps = [lap(n) for n in range(1, 31)]
    data = FakeSessionData([*laps, lap(30, s1_ms=1)], {("1", n): make_raw() for n in range(1, 31)})
    store = SlowStore()
    await process_session_telemetry(session_factory, store, FakeLoader(data), race_session_id)
    assert len(store.objects) == 30 and 1 < store.most <= 8
    async with session_factory() as s:
        rows = (await s.execute(select(LapRecord.lap_number, LapRecord.s1_ms))).all()
        files = await s.scalar(select(func.count()).select_from(TelemetryIndex))
    assert len(rows) == files == 30 and {n: ms for n, ms in rows}[30] == 1


async def test_a_session_whose_processing_was_cut_off_is_picked_up_again(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    async def leave(status: str, ago: timedelta) -> None:
        async with session_factory() as s:
            await s.merge(
                TelemetryStatus(
                    race_session_id=race_session_id, status=status, updated_at=utcnow() - ago
                )
            )
            await s.commit()

    await leave("processing", timedelta(hours=1))  # may still be running
    assert await sessions_needing_telemetry(session_factory) == []
    await leave("processing", timedelta(days=2))
    assert await sessions_needing_telemetry(session_factory) == [race_session_id]
    await leave("failed", timedelta(days=2))
    assert await sessions_needing_telemetry(session_factory) == []


async def test_task_is_a_noop_without_object_storage(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    # Production stays cost-free until S3 settings exist: no FastF1 download, no status row.
    from f1_worker.settings import telemetry_task

    loader = FakeLoader(FakeSessionData(VALID_THREE, TEL))
    ctx = {"session_factory": session_factory, "store": None, "telemetry_loader": loader}
    assert await telemetry_task(ctx, race_session_id) == 0
    assert loader.calls == 0
    async with session_factory() as s:
        assert await s.get(TelemetryStatus, race_session_id) is None


async def test_backfill_enqueues_recent_sessions_only_with_storage(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    from f1_worker.settings import telemetry_backfill_task

    class Arq:
        def __init__(self) -> None:
            self.jobs: list[tuple[str, tuple[object, ...]]] = []

        async def enqueue_job(self, name: str, *args: object, **kw: object) -> None:
            self.jobs.append((name, args))

    arq = Arq()
    base = {"session_factory": session_factory, "redis": arq, "telemetry_loader": None}
    assert await telemetry_backfill_task({**base, "store": None}) == 0
    assert await telemetry_backfill_task({**base, "store": MemoryStore()}) == 1
    assert arq.jobs == [("telemetry_task", (race_session_id,))]


async def test_failed_and_pre_2023_sessions_are_not_picked_nightly(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    # A permanent failure (e.g. OpenF1 has no data) must not hold one of the nightly slots
    # forever; failures are retried by hand with backfill_telemetry.py --force.
    async with session_factory() as s:
        s.add(TelemetryStatus(race_session_id=race_session_id, status="failed", error="x"))
        old = await s.get(RaceSession, race_session_id)
        assert old is not None
        s.add(
            RaceSession(
                race_id=old.race_id,
                type="Q",
                status="finished",
                starts_at=datetime(2022, 3, 19, 15, tzinfo=UTC),
            )
        )
        await s.commit()
    assert await sessions_needing_telemetry(session_factory, limit=3) == []


def _backfill() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "backfill_telemetry.py"
    spec = importlib.util.spec_from_file_location("backfill_telemetry", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("raw", "rounds"), [("1-3", [1, 2, 3]), ("5", [5]), ("1,4-5", [1, 4, 5]), ("3-1", [])]
)
def test_backfill_parses_rounds(raw: str, rounds: list[int]) -> None:
    assert _backfill().parse_rounds(raw) == rounds


async def test_backfill_resumes_and_force_resets_index_only(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    bf = _backfill()
    store = MemoryStore()
    loader = FakeLoader(FakeSessionData(VALID_THREE, TEL))
    assert await bf.select_sessions(session_factory, YEAR, [5], force=False) == [race_session_id]
    assert await bf.select_sessions(session_factory, YEAR, [6], force=False) == []
    await process_session_telemetry(session_factory, store, loader, race_session_id)
    # Safe resume: a ready session is skipped unless forced.
    assert await bf.select_sessions(session_factory, YEAR, [5], force=False) == []
    assert await bf.select_sessions(session_factory, YEAR, [5], force=True) == [race_session_id]
    async with session_factory() as s:
        n = await s.scalar(select(func.count()).select_from(TelemetryIndex))
        status = await s.get(TelemetryStatus, race_session_id)
    assert n == 0 and status is None
    assert len(store.objects) == 1  # objects are kept and rewritten in place on reprocess


async def test_backfill_staggers_jobs_for_the_openf1_rate_limit() -> None:
    calls: list[tuple[object, ...]] = []

    class FakeArq:
        async def enqueue_job(self, name: str, sid: uuid.UUID, **kw: object) -> object:
            calls.append((name, sid, kw["_job_id"], kw["_defer_by"]))
            return object()

    bf = _backfill()
    ids = [uuid.uuid4(), uuid.uuid4()]
    assert await bf.enqueue(FakeArq(), ids, progress=lambda *_: None) == 2
    assert [c[3] for c in calls] == [0, bf.STAGGER_S]
    assert calls[0][:3] == ("telemetry_task", ids[0], f"telemetry:{ids[0]}")


async def test_a_reprocessed_session_loses_laps_credited_to_the_wrong_driver(
    session_factory: async_sessionmaker[AsyncSession], race_session_id: uuid.UUID
) -> None:
    async def credited() -> set[str]:
        async with session_factory() as s:
            found: set[str] = set()
            for model in (LapRecord, TelemetryIndex):
                rows = await s.execute(
                    select(Driver.ref).join(model, model.driver_id == Driver.id).distinct()
                )
                found |= set(rows.scalars())
            return found

    async with session_factory() as s, s.begin():
        s.add(Driver(ref="norris", code="NOR", given_name="L", family_name="Norris", number=4))
    data = FakeSessionData(VALID_THREE, TEL)
    await process_session_telemetry(
        session_factory, MemoryStore(), FakeLoader(data), race_session_id
    )
    assert await credited() == {"max_verstappen"}  # 1 is Verstappen's number in our database
    entry = {"driver_number": 1, "name_acronym": "NOR", "last_name": "Norris"}
    data.entries = lambda: [entry]  # type: ignore[method-assign]
    store = MemoryStore()
    await process_session_telemetry(session_factory, store, FakeLoader(data), race_session_id)
    assert await credited() == {"norris"}  # but Norris drove it that day
    assert {k.split("/")[4] for k in store.objects} == {"norris"}


# OpenF1 can answer with a part of a session. Nothing that was known may be lost to that, and a
# session may not pass for ready with only a part of it.

CARS = {1: "VER", 4: "NOR"}


def answer(laps: dict[int, int], **over: Any) -> FakeSessionData:
    """What OpenF1 has when each car did so many laps, stopped on its second and named its tyre."""
    listed: list[LapSummary] = [
        lap(n, driver_ref=str(car), lap_time_ms=90_000 + 100 * car + n)
        for car, count in laps.items()
        for n in range(1, count + 1)
    ]
    data = FakeSessionData(
        listed, {(str(c), n): make_raw() for c, count in laps.items() for n in range(1, count + 1)}
    )
    data.entries = lambda: [  # type: ignore[method-assign]
        {"driver_number": c, "name_acronym": code} for c, code in CARS.items()
    ]
    records: dict[str, Any] = {
        "laps": [{"driver_number": int(x.driver_ref), "lap_number": x.lap_number} for x in listed],
        "pit": [{"driver_number": c, "lap_number": 2, "pit_duration": 22.0} for c in laps],
        "stints": [
            {
                "driver_number": c,
                "stint_number": 1,
                "compound": "SOFT",
                "lap_start": 1,
                "lap_end": count,
            }
            for c, count in laps.items()
        ],
    }
    data.records = records | over
    return data


@pytest.fixture
async def two_cars(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with session_factory() as s, s.begin():
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        season = Season(year=2025)
        s.add(season)
        s.add_all(
            Driver(ref=code.lower(), code=code, given_name="A", family_name=code, number=n)
            for n, code in CARS.items()
        )
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(2025, 3, 5)
        )
        s.add(race)
        await s.flush()
        rs = RaceSession(
            race_id=race.id,
            type="R",
            status="finished",
            starts_at=datetime(2025, 3, 5, 14, tzinfo=UTC),
        )
        s.add(rs)
        await s.flush()
        return rs.id


async def held(f: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    async with f() as s:
        out: dict[str, Any] = {
            m.__name__: await s.scalar(select(func.count()).select_from(m))
            for m in (LapRecord, TelemetryIndex, PitStop, Stint)
        }
        out["times"] = set((await s.scalars(select(LapRecord.lap_time_ms))).all())
        out["tyres"] = set((await s.scalars(select(Stint.compound))).all())
        out["status"] = await s.scalar(select(TelemetryStatus.status))
    return out


@pytest.mark.parametrize(
    ("laps", "tyres", "fits"),
    [
        ({1: 57, 4: 57}, {1: 57, 4: 57}, True),
        ({1: 57, 4: 57}, {1: 56, 4: 58}, True),  # off by one happens
        ({1: 57, 4: 57}, {}, True),  # tyres are published later
        ({1: 57, 4: 1}, {1: 57}, True),  # out on the first lap
        ({1: 57}, {1: 57, 4: 57}, False),  # a driver is missing from the laps
        ({1: 57, 4: 57}, {1: 57}, False),  # or from the tyres
        ({1: 40, 4: 40}, {1: 57, 4: 57}, False),  # the end is cut off
        ({}, {1: 57}, False),
    ],
)
def test_laps_and_tyres_have_to_agree(
    laps: dict[int, int], tyres: dict[int, int], fits: bool
) -> None:
    lists = (
        [
            {"driver_number": c, "lap_number": n}
            for c, count in laps.items()
            for n in range(1, count + 1)
        ],
        [{"driver_number": c, "lap_end": end} for c, end in tyres.items()],
    )
    if fits:
        check_complete(*lists)
    else:
        with pytest.raises(IncompleteAnswerError):
            check_complete(*lists)


async def test_a_smaller_answer_removes_nothing(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    store = MemoryStore()
    await process_session_telemetry(
        session_factory, store, FakeLoader(answer({1: 6, 4: 6})), two_cars
    )
    full = await held(session_factory)
    assert full["LapRecord"] == full["TelemetryIndex"] == 12 and full["PitStop"] == 2

    # Consistent in itself, but one driver and two laps short, with a time and a tyre unnamed.
    part = answer({1: 4})
    part._laps[0] = lap(1, driver_ref="1", lap_time_ms=None)
    part.records["stints"][0]["compound"] = None
    part.records["pit"] = []
    await process_session_telemetry(session_factory, store, FakeLoader(part), two_cars)
    assert await held(session_factory) == full


async def test_a_contradictory_answer_changes_nothing(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    cut = answer({1: 3, 4: 3}, stints=answer({1: 6, 4: 6}).records["stints"])
    with pytest.raises(IncompleteAnswerError):
        await process_session_telemetry(session_factory, MemoryStore(), FakeLoader(cut), two_cars)
    nothing = await held(session_factory)
    assert nothing["LapRecord"] == 0 and nothing["status"] == "waiting"

    store = MemoryStore()
    await process_session_telemetry(
        session_factory, store, FakeLoader(answer({1: 6, 4: 6})), two_cars
    )
    full = await held(session_factory)
    with pytest.raises(IncompleteAnswerError):
        await process_session_telemetry(session_factory, store, FakeLoader(cut), two_cars)
    assert await held(session_factory) == full and full["status"] == "ready"


async def test_a_session_without_most_of_its_car_data_isnt_ready(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    data = answer({1: 6, 4: 6})
    data._tel = {k: v for k, v in data._tel.items() if k[0] == "1" and k[1] < 6}
    with pytest.raises(IncompleteAnswerError, match="7 of its laps"):
        await process_session_telemetry(session_factory, MemoryStore(), FakeLoader(data), two_cars)
    now = await held(session_factory)
    assert now["status"] == "waiting" and now["TelemetryIndex"] == 0


@pytest.mark.parametrize("cut_off", [False, True])
async def test_an_interrupted_upload_is_taken_up_again(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID, cut_off: bool
) -> None:
    class Interrupted(MemoryStore):
        async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None:
            if len(self.objects) == 5:
                if cut_off:
                    await asyncio.sleep(60)  # until the run's time is up
                raise httpx.ConnectError("R2 is away")
            await super().aput_bytes(key, data, content_type)

    broken = Interrupted()
    loader = FakeLoader(answer({1: 6, 4: 6}))
    with pytest.raises(TimeoutError if cut_off else httpx.ConnectError):
        async with asyncio.timeout(1.5 if cut_off else 30):
            await process_session_telemetry(session_factory, broken, loader, two_cars)
    now = await held(session_factory)
    assert len(broken.objects) == 5
    # Not ready, nothing listed, and due again by itself.
    state = "processing" if cut_off else "waiting"
    assert (now["status"], now["LapRecord"], now["TelemetryIndex"]) == (state, 0, 0)

    store = MemoryStore()
    store.objects = dict(broken.objects)
    assert await process_session_telemetry(session_factory, store, loader, two_cars) == 12
    assert store.put_count == 7 and len(store.objects) == 12  # only what was missing
    done = await held(session_factory)
    assert (done["status"], done["LapRecord"], done["TelemetryIndex"]) == ("ready", 12, 12)
    async with session_factory() as s:
        listed = set(await s.scalars(select(TelemetryIndex.object_key)))
    assert listed == set(store.objects)


NOTHING = answer({}, stints=answer({1: 6, 4: 6}).records["stints"])  # as Azerbaijan 2025, Q


async def look(f: async_sessionmaker[AsyncSession], sid: uuid.UUID, data: Any) -> TelemetryStatus:
    with pytest.raises((IncompleteAnswerError, httpx.ConnectError)):
        await process_session_telemetry(f, MemoryStore(), FakeLoader(data), sid)
    return await _status(f, sid)


async def later(f: async_sessionmaker[AsyncSession], sid: uuid.UUID, **ago: int) -> bool:
    """So long after the last look, is it due?"""
    async with f() as s, s.begin():
        row = await s.get_one(TelemetryStatus, sid)
        row.updated_at = datetime.now(UTC) - timedelta(**ago)
    return await sessions_needing_telemetry(f) == [sid]


async def begins(f: async_sessionmaker[AsyncSession], sid: uuid.UUID, days_ago: int) -> None:
    async with f() as s, s.begin():
        started = datetime.now(UTC) - timedelta(days=days_ago)
        (await s.get_one(RaceSession, sid)).starts_at = started


async def test_what_openf1_hasnt_got_is_missing_once_seen_twice(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    f = session_factory
    await begins(f, two_cars, days_ago=100)
    first = await look(f, two_cars, NOTHING)
    assert (first.status, first.error) == ("waiting", "OpenF1 has no laps for this session")
    assert not await later(f, two_cars, hours=2)
    assert (await look(f, two_cars, NOTHING)).status == "waiting"  # too soon to tell them apart
    assert await later(f, two_cars, hours=4)
    assert (await look(f, two_cars, NOTHING)).status == "missing"

    # Looked for once a month, and not after a year.
    assert not await later(f, two_cars, days=29)
    assert await later(f, two_cars, days=31)
    assert (await look(f, two_cars, NOTHING)).status == "missing"
    await begins(f, two_cars, days_ago=366)
    assert not await later(f, two_cars, days=31)

    # OpenF1 has added it.
    done = FakeLoader(answer({1: 6, 4: 6}))
    assert await process_session_telemetry(f, MemoryStore(), done, two_cars) == 12
    assert (await _status(f, two_cars)).status == "ready"


async def test_an_outage_or_a_new_session_is_never_missing(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    f = session_factory
    await begins(f, two_cars, days_ago=100)
    for _ in range(3):
        assert (await look(f, two_cars, httpx.ConnectError("away"))).status == "waiting"
        assert await later(f, two_cars, hours=4)
    # The outage says nothing about the session, so this is the first look at it.
    assert (await look(f, two_cars, NOTHING)).status == "waiting"

    await begins(f, two_cars, days_ago=2)
    for _ in range(3):
        assert await later(f, two_cars, hours=4)
        assert (await look(f, two_cars, NOTHING)).status == "waiting"


async def test_our_own_mistakes_still_fail(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    for _ in range(2):
        with pytest.raises(ValueError, match="ours"):
            await process_session_telemetry(
                session_factory, MemoryStore(), FakeLoader(ValueError("ours")), two_cars
            )
        assert (await _status(session_factory, two_cars)).status == "failed"
        assert not await later(session_factory, two_cars, days=40)
    empty = answer({1: 6})
    empty.records["stints"], empty.records["laps"], empty._laps = [], [], []
    assert (await look(session_factory, two_cars, empty)).status == "waiting"  # not "ready", empty


async def test_an_incomplete_answer_is_tried_again_while_the_session_is_new(
    session_factory: async_sessionmaker[AsyncSession], two_cars: uuid.UUID
) -> None:
    async with session_factory() as s, s.begin():
        (await s.get_one(RaceSession, two_cars)).starts_at = datetime.now(UTC) - timedelta(days=1)
    cut = answer({1: 3}, stints=answer({1: 6}).records["stints"])
    with pytest.raises(IncompleteAnswerError):
        await process_session_telemetry(session_factory, MemoryStore(), FakeLoader(cut), two_cars)
    assert (await held(session_factory))["status"] == "waiting"
