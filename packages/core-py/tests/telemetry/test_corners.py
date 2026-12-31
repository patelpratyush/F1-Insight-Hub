from dataclasses import replace

import numpy as np
import pytest
from f1_core.telemetry.circuit import Circuit, Corner, place_lap
from f1_core.telemetry.corners import compare_corners
from f1_core.telemetry.resample import ResampledLap

L = 2000.0
dist = np.linspace(0, L, 501)


def corner(number: int, start: float, apex: float, end: float) -> Corner:
    return Corner(number, start, apex, end, "left", 90.0, 60.0)


def make_circuit(*corners: Corner) -> Circuit:
    n = 500
    angle = np.arange(n) / n * 2 * np.pi
    r = L / 2 / np.pi
    return Circuit(
        length_m=L,
        driven_m=L,
        step_m=L / n,
        s_m=np.arange(n) * L / n,
        x_m=r * np.sin(angle),
        y_m=-r * np.cos(angle),
        z_m=None,
        curvature=np.full(n, 1 / r),
        spread_m=0.5,
        laps_used=9,
        metres_per_unit=1.0,
        origin=(0.0, 0.0, 0.0),
        corners=corners,
    )


def make_lap(
    slow: dict[float, float], brake_at: dict[float, float] | None = None, throttle_after: float = 40
) -> ResampledLap:
    """300 km/h except for a dip at each apex; braking from the given point to the apex."""
    speed = np.full(len(dist), 300.0)
    brake = np.zeros(len(dist), dtype=bool)
    throttle = np.full(len(dist), 100.0)
    for apex, low in slow.items():
        speed = np.minimum(speed, low + np.abs(dist - apex) * 1.2)
        begin = (brake_at or {}).get(apex)
        if begin is not None:
            brake |= (dist >= begin) & (dist < apex)
            throttle[(dist >= begin) & (dist < apex + throttle_after)] = 0
    v = speed / 3.6
    t = np.concatenate(([0.0], np.cumsum(np.diff(dist) / ((v[1:] + v[:-1]) / 2))))
    r = L / 2 / np.pi
    return ResampledLap(
        distance_m=dist,
        time_s=t,
        speed_kph=speed,
        throttle_pct=throttle,
        brake=brake,
        gear=np.where(speed < 150, 3, 8).astype(np.int64),
        rpm=np.full(len(dist), 11000.0),
        x=r * np.sin(dist / r),
        y=-r * np.cos(dist / r),
        lap_time_ms=int(t[-1] * 1000),
        quality="good",
    )


CIRCUIT = make_circuit(corner(1, 480, 500, 540), corner(2, 1380, 1400, 1450))


def compare(a: ResampledLap, b: ResampledLap, circuit: Circuit = CIRCUIT):  # type: ignore[no-untyped-def]
    return compare_corners(
        circuit, a, place_lap(circuit, a), b, place_lap(circuit, b), ("AAA", "BBB")
    )


def test_corner_times_add_up_to_the_lap_difference() -> None:
    a = make_lap({500: 100, 1400: 120})
    b = make_lap({500: 90, 1400: 125})
    rows = compare(a, b)
    assert [c.corners[0].number for c in rows] == [1, 2]
    assert rows[0].zone_start_m == 0 and rows[-1].zone_end_m == pytest.approx(L)
    assert sum(r.delta_s for r in rows) == pytest.approx(b.time_s[-1] - a.time_s[-1], abs=1e-6)
    assert rows[0].delta_s > 0 > rows[1].delta_s  # positive: a quicker


def test_measures_come_from_the_trace() -> None:
    row = compare(make_lap({500: 100}, {500: 380}), make_lap({500: 100}, {500: 380}))[0]
    assert row.a.min_kph == pytest.approx(100, abs=4)
    assert row.a.min_at_m == pytest.approx(500, abs=8)
    assert row.a.brake_start_m == pytest.approx(380, abs=8)
    assert row.a.gear_at_min == 3
    assert row.a.throttle_on_m == pytest.approx(540, abs=8)
    assert row.a.entry_kph > row.a.min_kph and row.a.exit_kph > row.a.min_kph


def test_braking_difference_is_stated_only_beyond_the_sample_spacing() -> None:
    early, late = make_lap({500: 100}, {500: 360}), make_lap({500: 100}, {500: 420})
    assert any("BBB brakes about 60 m later than AAA" in n for n in compare(early, late)[0].notes)
    near = make_lap({500: 100}, {500: 368})
    assert any("too close to call" in n for n in compare(early, near)[0].notes)


def test_only_one_car_braking_is_reported() -> None:
    notes = compare(make_lap({500: 200}, {500: 450}), make_lap({500: 200}))[0].notes
    assert "Only AAA touches the brake." in notes


def test_faster_minimum_and_earlier_throttle_are_reported() -> None:
    a = make_lap({500: 100}, {500: 400}, throttle_after=20)
    b = make_lap({500: 112}, {500: 400}, throttle_after=90)
    notes = compare(a, b)[0].notes
    assert any(n.startswith("BBB carries 12 km/h more at the slowest point") for n in notes)
    assert any(n.startswith("AAA is back at full throttle about 7") for n in notes)


def test_linked_corners_are_one_movement() -> None:
    chicane = make_circuit(
        corner(1, 480, 500, 505), corner(2, 508, 518, 540), corner(3, 1380, 1400, 1450)
    )
    slow: dict[float, float] = {500: 100, 518: 100, 1400: 90}
    rows = compare(make_lap(slow), make_lap(slow), chicane)
    assert [[c.number for c in r.corners] for r in rows] == [[1, 2], [3]]


def test_frozen_speed_data_makes_a_corner_unreliable() -> None:
    a, b = make_lap({500: 100, 1400: 90}), make_lap({500: 100, 1400: 90})
    path = place_lap(CIRCUIT, a)
    jump = np.where(path.progress_m > 450, 90.0, 0.0)
    rows = compare_corners(
        CIRCUIT, a, replace(path, correction_m=jump), b, place_lap(CIRCUIT, b), ("AAA", "BBB")
    )
    assert not rows[0].reliable and rows[1].reliable
    assert rows[0].notes == ("AAA has frozen data here, so this corner can't be compared.",)


def test_no_corners_gives_no_rows() -> None:
    a = make_lap({500: 100})
    assert compare(a, a, make_circuit()) == ()
