"""Historical lap telemetry from OpenF1's free API (2023 onwards).

FastF1 would be the usual source, but F1's timing archive now requires an F1 TV subscription.
`load()` fetches the lists of a session. `drivers()` then downloads the car data, a few drivers with
each request and only from the first lap to the last: 13 requests for a race instead of 45. Requests
are paced for the free tier's 30 a minute.
"""

import asyncio
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import batched
from typing import Any, Protocol

import httpx
import numpy as np
from f1_core.telemetry.resample import RawLap
from f1_core.telemetry.sectors import LapSummary

from f1_worker.scheduling import match_session_key

BASE = "https://api.openf1.org/v1"
FIRST_TELEMETRY_YEAR = 2023
REQUEST_GAP_S = 2.1  # from start to start: 30 requests/min free tier, with margin
DRIVERS_AT_ONCE = 5  # 13 to 17 MB of JSON for a race, which OpenF1 answers in 5 s
MARGIN = timedelta(
    minutes=1
)  # samples before the first lap and after the last, to interpolate from
DELETED = re.compile(r"CAR (\d+) .*DELETED.* LAP (\d+)\b")


class UnsupportedSessionError(Exception):
    pass


@dataclass
class Traffic:
    requests: int = 0
    seconds: float = 0.0  # waiting for our turn included


class SessionData(Protocol):
    traffic: Traffic
    records: dict[str, list[dict[str, Any]]]  # OpenF1's own rows: laps, pit, stints

    def entries(self) -> list[dict[str, Any]]:
        """OpenF1's entry list: driver_number, name_acronym, last_name."""
        ...

    def laps(self) -> list[LapSummary]: ...

    def drivers(self) -> AsyncIterator[set[str]]:
        """Downloads the car data. Each time some arrived, names the drivers it is for."""
        ...

    def lap_telemetry(self, driver_key: str, lap_number: int) -> RawLap | None: ...


def _ts(raw: str) -> datetime:
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)


def _ms(seconds: Any) -> int | None:
    return None if seconds is None else round(float(seconds) * 1000)


@dataclass(frozen=True)
class _Channels:
    t: np.ndarray  # epoch seconds
    speed: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray
    gear: np.ndarray
    rpm: np.ndarray
    pos_t: np.ndarray
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray


class OpenF1Session:
    def __init__(
        self,
        laps: list[LapSummary],
        windows: dict[tuple[str, int], tuple[float, float]],
        records: dict[str, list[dict[str, Any]]],
        download: Callable[[list[int]], Awaitable[dict[str, _Channels]]],
        traffic: Traffic,
    ) -> None:
        self._laps, self._windows, self._download = laps, windows, download
        self._channels: dict[str, _Channels] = {}
        self.records, self.traffic = records, traffic

    def entries(self) -> list[dict[str, Any]]:
        return self.records["drivers"]

    def laps(self) -> list[LapSummary]:
        return self._laps

    async def drivers(self) -> AsyncIterator[set[str]]:
        numbers = sorted({int(driver) for driver, _ in self._windows})
        for group in batched(numbers, DRIVERS_AT_ONCE, strict=False):
            self._channels |= await self._download(list(group))
            yield {str(n) for n in group}

    def lap_telemetry(self, driver_key: str, lap_number: int) -> RawLap | None:
        window = self._windows.get((driver_key, lap_number))
        ch = self._channels.get(driver_key)
        if window is None or ch is None or len(ch.t) == 0:
            return None
        start, end = window
        inside = (ch.t > start) & (ch.t < end)
        if inside.sum() < 2:
            return None
        # Pad with samples interpolated at the exact lap start and end (from the neighbouring
        # samples), so the lap spans 0 .. lap_duration and deltas at the line are exact.
        t = np.concatenate(([start], ch.t[inside], [end]))

        def cont(v: np.ndarray) -> np.ndarray:
            out: np.ndarray = np.interp(t, ch.t, v)
            return out

        def step(v: np.ndarray) -> np.ndarray:  # gear and brake: last known value
            i = np.searchsorted(ch.t, t, side="right").clip(1, len(ch.t)) - 1
            out: np.ndarray = v[i]
            return out

        has_pos = len(ch.pos_t) >= 2
        lap = next(
            (
                lap
                for lap in self._laps
                if (lap.driver_ref, lap.lap_number) == (driver_key, lap_number)
            ),
            None,
        )
        return RawLap(
            t_s=t - start,
            speed_kph=cont(ch.speed),
            throttle_pct=cont(ch.throttle),
            brake=step(ch.brake),
            gear=step(ch.gear),
            rpm=cont(ch.rpm),
            x=np.interp(t, ch.pos_t, ch.x) if has_pos else np.zeros(len(t)),
            y=np.interp(t, ch.pos_t, ch.y) if has_pos else np.zeros(len(t)),
            lap_time_ms=lap.lap_time_ms if lap else None,
            z=np.interp(t, ch.pos_t, ch.z) if has_pos else None,
        )


def _num(rows: list[dict[str, Any]], key: str, dtype: Any = np.float64) -> np.ndarray:
    return np.array([0 if r.get(key) is None else r[key] for r in rows], dtype=dtype)


def _channels(car: list[dict[str, Any]], pos: list[dict[str, Any]]) -> _Channels:
    car = sorted((r for r in car if r.get("date")), key=lambda r: r["date"])
    pos = sorted((r for r in pos if r.get("date")), key=lambda r: r["date"])
    return _Channels(
        t=np.array([_ts(r["date"]).timestamp() for r in car], dtype=np.float64),
        speed=_num(car, "speed"),
        throttle=_num(car, "throttle"),
        brake=_num(car, "brake") > 0,  # OpenF1 brake is 0 or 100
        gear=_num(car, "n_gear", np.int64),
        rpm=_num(car, "rpm"),
        pos_t=np.array([_ts(r["date"]).timestamp() for r in pos], dtype=np.float64),
        x=_num(pos, "x"),
        y=_num(pos, "y"),
        z=_num(pos, "z"),
    )


def _by_driver(
    car: list[dict[str, Any]], pos: list[dict[str, Any]], numbers: list[int]
) -> dict[str, _Channels]:
    rows: dict[int, tuple[list[dict[str, Any]], list[dict[str, Any]]]]
    rows = {n: ([], []) for n in numbers}
    for kind, samples in enumerate((car, pos)):
        for r in samples:
            if (own := rows.get(r["driver_number"])) is not None:
                own[kind].append(r)
    return {str(n): _channels(*own) for n, own in rows.items()}


def _summaries(
    records: dict[str, list[dict[str, Any]]],
) -> tuple[list[LapSummary], dict[tuple[str, int], tuple[float, float]]]:
    """The laps, and when each that has a time began and ended."""
    pit_rows, stint_rows = records["pit"], records["stints"]
    pit_in = {(str(r["driver_number"]), r["lap_number"]) for r in pit_rows if r.get("lap_number")}
    # shortcut: "(NEXT LAP)" deletions name no lap number and are not detected; add if needed.
    deleted = {
        (m.group(1), int(m.group(2)))
        for r in records["race_control"]
        if (m := DELETED.search(r.get("message") or ""))
    }

    def compound(driver: str, lap_number: int) -> str | None:
        for s in stint_rows:
            if str(s.get("driver_number")) == driver and s.get("lap_start") is not None:
                end = s.get("lap_end") or 10_000
                if s["lap_start"] <= lap_number <= end:
                    return str(s["compound"]) if s.get("compound") else None
        return None

    laps: list[LapSummary] = []
    windows: dict[tuple[str, int], tuple[float, float]] = {}
    for r in records["laps"]:
        driver, n = str(r["driver_number"]), int(r["lap_number"])
        laps.append(
            LapSummary(
                driver_ref=driver,
                lap_number=n,
                lap_time_ms=_ms(r.get("lap_duration")),
                s1_ms=_ms(r.get("duration_sector_1")),
                s2_ms=_ms(r.get("duration_sector_2")),
                s3_ms=_ms(r.get("duration_sector_3")),
                is_pit_in=(driver, n) in pit_in,
                is_pit_out=bool(r.get("is_pit_out_lap")),
                deleted=(driver, n) in deleted,
                compound=compound(driver, n),
            )
        )
        if r.get("date_start") and r.get("lap_duration"):
            start = _ts(r["date_start"])
            end = start + timedelta(seconds=float(r["lap_duration"]))
            windows[(driver, n)] = (start.timestamp(), end.timestamp())
    return laps, windows


class OpenF1TelemetryLoader:
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.client = client or httpx.AsyncClient(timeout=60.0)
        self._sleep = sleep
        self._next = 0.0
        self.traffic = Traffic()

    async def _get(self, path: str) -> list[dict[str, Any]]:
        started = time.monotonic()
        try:
            for attempt in range(4):
                if (wait := self._next - time.monotonic()) > 0:
                    await self._sleep(wait)
                self._next = time.monotonic() + REQUEST_GAP_S
                self.traffic.requests += 1
                resp = await self.client.get(f"{BASE}/{path}")
                if resp.status_code == 404:  # OpenF1's "no results"
                    return []
                if resp.status_code == 429 and attempt < 3:
                    await self._sleep(float(resp.headers.get("retry-after", 10)))
                    continue
                resp.raise_for_status()  # anything else fails the job visibly
                data: list[dict[str, Any]] = await asyncio.to_thread(resp.json)
                return data
        finally:
            self.traffic.seconds += time.monotonic() - started
        raise RuntimeError("unreachable")

    async def _samples(self, kind: str, numbers: list[int], rest: str) -> list[dict[str, Any]]:
        """Several drivers' samples in one answer, or in halves if that is too much for OpenF1."""
        few = f"driver_number>={numbers[0]}&driver_number<={numbers[-1]}"
        try:
            return await self._get(f"{kind}?{few}&{rest}")
        except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
            if len(numbers) == 1 or (
                isinstance(exc, httpx.HTTPStatusError)
                and exc.response.status_code < 500
                and exc.response.status_code not in (413, 422)
            ):
                raise
        half = len(numbers) // 2
        return [
            *await self._samples(kind, numbers[:half], rest),
            *await self._samples(kind, numbers[half:], rest),
        ]

    async def load(
        self, year: int, rnd: int, session_type: str, starts_at: datetime, key: int | None
    ) -> SessionData:
        if year < FIRST_TELEMETRY_YEAR:
            raise UnsupportedSessionError(f"Telemetry unavailable before {FIRST_TELEMETRY_YEAR}")
        self.traffic = Traffic()
        if key is None:
            from f1_db.models import RaceSession

            probe = RaceSession(type=session_type, starts_at=starts_at)
            match = match_session_key(probe, await self._get(f"sessions?year={year}"))
            if match is None:
                raise UnsupportedSessionError("Session not found in OpenF1")
            key = match[0]
        lists = ("drivers", "laps", "pit", "stints", "race_control")
        records = {name: await self._get(f"{name}?session_key={key}") for name in lists}
        laps, windows = _summaries(records)

        def at(seconds: float) -> str:
            return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S")

        async def download(numbers: list[int]) -> dict[str, _Channels]:
            first = min(start for start, _ in windows.values()) - MARGIN.total_seconds()
            last = max(end for _, end in windows.values()) + MARGIN.total_seconds()
            rest = f"session_key={key}&date>={at(first)}&date<={at(last)}"
            car = await self._samples("car_data", numbers, rest)
            pos = await self._samples("location", numbers, rest)
            for kind, samples in (("car_data", car), ("location", pos)):
                for n in set(numbers) - {r["driver_number"] for r in samples}:
                    samples += await self._samples(kind, [n], rest)  # left out by mistake?
            return await asyncio.to_thread(_by_driver, car, pos, numbers)

        return OpenF1Session(laps, windows, records, download, self.traffic)
