from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np
import pytest
import respx
from f1_worker.sources.openf1_telemetry import (
    REQUEST_GAP_S,
    OpenF1TelemetryLoader,
    SessionData,
    UnsupportedSessionError,
)

BASE = "https://api.openf1.org/v1"
KEY = 9472
T0 = datetime(2024, 3, 2, 15, 0, tzinfo=UTC)


def iso(sec: float) -> str:
    return (T0 + timedelta(seconds=sec)).isoformat()


LAPS: list[dict[str, Any]] = [
    {
        "driver_number": 1,
        "lap_number": 1,
        "lap_duration": 100.0,
        "date_start": iso(0),
        "duration_sector_1": 33.0,
        "duration_sector_2": 33.0,
        "duration_sector_3": 34.0,
        "is_pit_out_lap": True,
    },
    {
        "driver_number": 1,
        "lap_number": 2,
        "lap_duration": 90.0,
        "date_start": iso(100),
        "duration_sector_1": 30.0,
        "duration_sector_2": None,
        "duration_sector_3": 30.0,
        "is_pit_out_lap": False,
    },
    {
        "driver_number": 1,
        "lap_number": 3,
        "lap_duration": 89.0,
        "date_start": iso(190),
        "is_pit_out_lap": False,
    },
    {
        "driver_number": 1,
        "lap_number": 4,
        "lap_duration": 95.0,
        "date_start": iso(279),
        "is_pit_out_lap": False,
    },
    {"driver_number": 16, "lap_number": 1, "lap_duration": None, "date_start": None},
]
ENTRIES = [{"driver_number": 1, "name_acronym": "VER", "last_name": "Verstappen"}]
PIT = [{"driver_number": 1, "lap_number": 4, "pit_duration": 22.0}]
STINTS = [
    {"driver_number": 1, "stint_number": 1, "compound": "SOFT", "lap_start": 1, "lap_end": 4},
    {"driver_number": 1, "stint_number": 2, "compound": "HARD", "lap_start": 5, "lap_end": None},
]
RC = [
    {"message": "CAR 1 (VER) TIME 1:29.000 DELETED - TRACK LIMITS AT TURN 4 LAP 3 15:04:39"},
    {"message": "GREEN LIGHT - PIT EXIT OPEN"},
]
CAR = [
    {
        "driver_number": 1,
        "date": iso(s),
        "speed": 200 + s,
        "throttle": 90,
        "brake": 100 if s == 150 else 0,
        "n_gear": 7,
        "rpm": 11000,
    }
    for s in range(0, 380, 5)
]
POS = [
    {"driver_number": 1, "date": iso(s), "x": float(s), "y": float(-s), "z": s / 10}
    for s in range(0, 380, 10)
]


def mock_session(**over: Any) -> None:
    bodies: dict[str, Any] = {
        "drivers": ENTRIES,
        "laps": LAPS,
        "pit": PIT,
        "stints": STINTS,
        "race_control": RC,
    }
    bodies.update(over)
    for ep, body in bodies.items():
        respx.get(f"{BASE}/{ep}?session_key={KEY}").mock(
            return_value=httpx.Response(200, json=body)
        )
    for kind, rows in (("car_data", CAR), ("location", POS)):
        respx.get(url__startswith=f"{BASE}/{kind}?").mock(side_effect=answer(rows))


def answer(rows: list[dict[str, Any]]) -> Callable[[httpx.Request], httpx.Response]:
    """What OpenF1 does with our filters on the driver number and the time."""

    def reply(request: httpx.Request) -> httpx.Response:
        asked = dict(request.url.params.multi_items())
        low, high = int(asked["driver_number>"]), int(asked["driver_number<"])
        since, until = (datetime.fromisoformat(asked[f"date{x}"] + "+00:00") for x in "><")
        found = [
            r
            for r in rows
            if low <= r["driver_number"] <= high
            and since <= datetime.fromisoformat(r["date"]) <= until
        ]
        return httpx.Response(200, json=found) if found else httpx.Response(404)

    return reply


async def downloaded(data: SessionData) -> SessionData:
    async for _ in data.drivers():
        pass
    return data


class Sleeps:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, s: float) -> None:
        self.calls.append(s)


@respx.mock
async def test_lap_flags_from_laps_pit_stints_and_race_control() -> None:
    mock_session()
    data = await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY)
    assert data.entries() == ENTRIES
    by = {(lap.driver_ref, lap.lap_number): lap for lap in data.laps()}
    assert by[("1", 1)].is_pit_out and by[("1", 4)].is_pit_in and by[("1", 3)].deleted
    assert not (by[("1", 2)].is_pit_in or by[("1", 2)].is_pit_out or by[("1", 2)].deleted)
    assert by[("1", 2)].sectors_ms == (30000, None, 30000) and by[("1", 2)].compound == "SOFT"
    assert by[("16", 1)].lap_time_ms is None


@respx.mock
async def test_lap_telemetry_slices_the_lap_and_interpolates_position() -> None:
    mock_session()
    data = await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY)
    await downloaded(data)
    raw = data.lap_telemetry("1", 2)  # 100 s .. 190 s
    assert raw is not None
    assert raw.t_s[0] == 0.0 and raw.t_s[-1] == 90.0 and len(raw.t_s) == 19
    assert raw.speed_kph[0] == 300.0 and raw.brake.sum() == 1 and raw.gear.dtype == np.int64
    np.testing.assert_allclose(raw.x, np.arange(100, 191, 5, dtype=float))
    assert raw.z is not None
    np.testing.assert_allclose(raw.z, raw.x / 10)
    assert raw.lap_time_ms == 90000
    assert data.lap_telemetry("16", 1) is None  # no lap window
    assert data.lap_telemetry("1", 99) is None


@respx.mock
async def test_resolves_session_key_by_date_when_unknown() -> None:
    mock_session()
    respx.get(f"{BASE}/sessions?year=2024").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "session_key": KEY,
                    "session_name": "Race",
                    "date_start": iso(120),
                    "date_end": iso(7200),
                },
            ],
        )
    )
    data = await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, None)
    assert len(data.laps()) == 5


async def test_before_2023_is_unsupported() -> None:
    with pytest.raises(UnsupportedSessionError, match="before 2023"):
        await OpenF1TelemetryLoader(sleep=Sleeps()).load(2022, 1, "R", T0, KEY)


@respx.mock
async def test_paces_requests_and_retries_429() -> None:
    mock_session()
    respx.get(f"{BASE}/pit?session_key={KEY}").mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "7"}),
            httpx.Response(200, json=PIT),
        ]
    )
    sleeps = Sleeps()
    data = await downloaded(await OpenF1TelemetryLoader(sleep=sleeps).load(2024, 1, "R", T0, KEY))
    assert 7.0 in sleeps.calls
    assert data.traffic.requests == 8  # 5 lists, one of them twice, and 2 for the drivers
    # Nothing here takes any time, so every request but the first has waited for its turn.
    waits = [s for s in sleeps.calls if s != 7.0]
    assert waits == [pytest.approx(REQUEST_GAP_S, abs=0.1)] * 7


@respx.mock
async def test_a_driver_missing_from_an_answer_is_asked_for_alone() -> None:
    laps: list[dict[str, Any]] = [{**LAPS[1], "driver_number": n} for n in (1, 4, 16)]
    mock_session(laps=laps)
    rows = [{**r, "driver_number": n} for n in (1, 4, 16) for r in CAR]
    asked: list[str] = []

    def without_4(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["driver_number>"])
        shown = rows if len(asked) > 1 else [r for r in rows if r["driver_number"] != 4]
        return answer(shown)(request)

    respx.get(url__startswith=f"{BASE}/car_data?").mock(side_effect=without_4)
    data = await downloaded(await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY))
    assert asked == ["1", "4"]
    assert data.lap_telemetry("4", 2) is not None


@respx.mock
async def test_asks_for_fewer_drivers_when_openf1_cant_answer() -> None:
    laps: list[dict[str, Any]] = [{**LAPS[1], "driver_number": n} for n in (1, 4, 16, 63, 81)]
    mock_session(laps=laps)
    asked: list[tuple[int, int]] = []
    rows = [{**r, "driver_number": n} for n in (1, 4, 16, 63, 81) for r in CAR]

    def too_much(request: httpx.Request) -> httpx.Response:
        p = dict(request.url.params.multi_items())
        asked.append((int(p["driver_number>"]), int(p["driver_number<"])))
        return httpx.Response(504) if asked[-1] in ((1, 81), (16, 81)) else answer(rows)(request)

    respx.get(url__startswith=f"{BASE}/car_data?").mock(side_effect=too_much)
    data = await downloaded(await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY))
    assert asked == [(1, 81), (1, 4), (16, 81), (16, 16), (63, 81)]
    assert all(data.lap_telemetry(str(n), 2) is not None for n in (1, 4, 16, 63, 81))


@respx.mock
async def test_server_error_fails_loudly() -> None:
    mock_session()
    respx.get(f"{BASE}/laps?session_key={KEY}").mock(return_value=httpx.Response(500))
    with pytest.raises(httpx.HTTPStatusError):
        await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY)


@respx.mock
async def test_lap_is_padded_to_its_exact_start_and_end() -> None:
    # Samples every 5 s; this lap runs 102.5 s .. 192.5 s, between samples. The lap must still
    # span exactly 0 .. lap_duration so deltas at the line equal the lap-time difference.
    laps = [
        {
            "driver_number": 1,
            "lap_number": 2,
            "lap_duration": 90.0,
            "date_start": iso(102.5),
            "is_pit_out_lap": False,
        }
    ]
    mock_session(laps=laps)
    data = await OpenF1TelemetryLoader(sleep=Sleeps()).load(2024, 1, "R", T0, KEY)
    await downloaded(data)
    raw = data.lap_telemetry("1", 2)
    assert raw is not None
    assert raw.t_s[0] == 0.0 and raw.t_s[-1] == pytest.approx(90.0)
    assert raw.speed_kph[0] == pytest.approx(302.5)  # interpolated between 300 and 305 kph
    assert raw.speed_kph[-1] == pytest.approx(392.5)
    assert raw.x[0] == pytest.approx(102.5) and np.all(np.diff(raw.t_s) > 0)
