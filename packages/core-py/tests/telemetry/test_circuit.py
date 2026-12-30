from dataclasses import replace

import numpy as np
import pytest
from f1_core.telemetry.circuit import (
    Circuit,
    build_circuit,
    find_corners,
    metres_per_unit,
    place_lap,
)
from f1_core.telemetry.resample import RawLap, ResampledLap, resample_lap

STRAIGHT, RADIUS = 900.0, 60.0
LENGTH = 2 * STRAIGHT + 2 * np.pi * RADIUS


def oval(s: np.ndarray, side: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Two straights joined by left-hand half circles, `side` metres to the left of the line."""
    s = np.mod(s, LENGTH)
    r = RADIUS - side
    turn = np.pi * RADIUS
    a1 = (s - STRAIGHT) / RADIUS - np.pi / 2
    a2 = (s - 2 * STRAIGHT - turn) / RADIUS + np.pi / 2
    x = np.select(
        [s < STRAIGHT, s < STRAIGHT + turn, s < 2 * STRAIGHT + turn],
        [s, STRAIGHT + r * np.cos(a1), 2 * STRAIGHT + turn - s],
        r * np.cos(a2),
    )
    y = np.select(
        [s < STRAIGHT, s < STRAIGHT + turn, s < 2 * STRAIGHT + turn],
        [np.full_like(s, side), RADIUS + r * np.sin(a1), np.full_like(s, 2 * RADIUS - side)],
        RADIUS + r * np.sin(a2),
    )
    return x, y


def lap(
    seconds: float = 40.0,
    phase: float = 0.0,
    side: float = 0.0,
    z: bool = True,
    end: float = 1.0,
    start_m: float = 0.0,
) -> ResampledLap:
    """A steady lap sampled 4 times a second, like the feed. Positions in tenths of a metre."""
    t = np.unique(np.concatenate(([0.0], np.arange(phase, seconds * end, 0.25), [seconds * end])))
    s = t / seconds * LENGTH + start_m
    x, y = oval(s, side)
    n = len(t)
    return resample_lap(
        RawLap(
            t_s=t,
            speed_kph=np.full(n, LENGTH / seconds * 3.6),
            throttle_pct=np.full(n, 100.0),
            brake=np.zeros(n, dtype=bool),
            gear=np.full(n, 7, dtype=np.int64),
            rpm=np.full(n, 11000.0),
            x=x * 10 + 5000,
            y=y * 10 - 2000,
            lap_time_ms=int(seconds * 1000),
            z=(np.sin(s / LENGTH * 2 * np.pi) * 100 + 300) if z else None,
        )
    )


def laps(n: int = 12, **over: bool) -> list[ResampledLap]:
    return [lap(40 + i * 0.05, phase=0.02 * i, side=((i % 5) - 2) * 0.6, **over) for i in range(n)]


@pytest.fixture(scope="module")
def circuit() -> Circuit:
    return build_circuit(laps())


def test_unit_scale_is_verified_against_speed_over_time() -> None:
    assert metres_per_unit(laps()) == 0.1
    feet = [replace(one, x=one.x * 2, y=one.y * 2) for one in laps()]
    assert metres_per_unit(feet) == pytest.approx(0.05, rel=0.02)


def test_reference_line_has_the_right_length_shape_and_start(circuit: Circuit) -> None:
    assert circuit.length_m == pytest.approx(LENGTH, rel=0.006)
    assert np.ptp(circuit.x_m) == pytest.approx(STRAIGHT + 2 * RADIUS, abs=4)
    assert np.ptp(circuit.y_m) == pytest.approx(2 * RADIUS, abs=3)
    x0, y0 = circuit.x_m[0] + circuit.origin[0], circuit.y_m[0] + circuit.origin[1]
    assert (x0, y0) == (pytest.approx(500, abs=6), pytest.approx(-200, abs=2))
    # Evenly spaced and closed: the last station is one step from the first.
    gaps = np.hypot(np.diff(circuit.x_m), np.diff(circuit.y_m))
    assert gaps.max() < circuit.step_m * 1.05
    assert np.hypot(
        circuit.x_m[0] - circuit.x_m[-1], circuit.y_m[0] - circuit.y_m[-1]
    ) == pytest.approx(circuit.step_m, rel=0.1)


def test_corners_are_found_with_direction_radius_and_angle(circuit: Circuit) -> None:
    assert [c.number for c in circuit.corners] == [1, 2]
    for c, apex in zip(
        circuit.corners,
        (STRAIGHT + np.pi * RADIUS / 2, 2 * STRAIGHT + 1.5 * np.pi * RADIUS),
        strict=True,
    ):
        assert c.direction == "left"
        assert c.turn_deg == pytest.approx(180, abs=12)
        assert c.radius_m == pytest.approx(RADIUS, rel=0.12)
        assert c.apex_m == pytest.approx(apex, abs=20)


def test_elevation_is_kept_when_the_source_has_it_and_absent_otherwise(circuit: Circuit) -> None:
    assert circuit.z_m is not None and np.ptp(circuit.z_m) == pytest.approx(20, abs=1.5)
    assert circuit.z_m.min() == 0
    assert build_circuit(laps(z=False)).z_m is None


def test_too_few_laps_or_no_positions_is_an_error() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        build_circuit(laps(2))
    blank = [replace(one, x=one.x * 0, y=one.y * 0) for one in laps()]
    with pytest.raises(ValueError, match="have 0"):
        build_circuit(blank)


def test_degraded_laps_are_used_only_when_there_are_not_enough_good_ones() -> None:
    mixed = [replace(one, quality="degraded" if i < 5 else "good") for i, one in enumerate(laps(9))]
    assert build_circuit(mixed).laps_used == 4
    assert build_circuit([replace(one, quality="degraded") for one in laps(5)]).laps_used == 5


def test_placed_lap_starts_and_ends_on_the_line_and_only_moves_forward(circuit: Circuit) -> None:
    path = place_lap(circuit, lap(41.0, phase=0.1))
    assert path.complete and path.start_ok
    assert path.progress_m[0] == pytest.approx(0, abs=1e-6)
    assert path.progress_m[-1] == pytest.approx(circuit.length_m, abs=1e-3)
    assert np.all(np.diff(path.progress_m) > 0)
    half = np.interp(20.5, path.time_s, path.progress_m)
    assert half == pytest.approx(circuit.length_m / 2, abs=6)


def test_lateral_offset_is_measured_to_the_left(circuit: Circuit) -> None:
    left = place_lap(circuit, lap(side=3.0))
    right = place_lap(circuit, lap(side=-3.0))
    assert np.median(left.lateral_m) - np.median(right.lateral_m) == pytest.approx(6, abs=1)


def test_lap_with_a_wrong_start_time_is_flagged_not_forced_onto_the_line(circuit: Circuit) -> None:
    path = place_lap(circuit, lap(start_m=60.0))
    assert not path.start_ok
    assert path.start_offset_m == pytest.approx(60, abs=8)


def test_truncated_lap_is_not_stretched_to_a_full_one(circuit: Circuit) -> None:
    path = place_lap(circuit, lap(end=0.6))
    assert not path.complete
    assert path.progress_m[-1] == pytest.approx(circuit.length_m * 0.6, abs=15)


def test_frozen_positions_are_bridged(circuit: Circuit) -> None:
    good = lap()
    x, y = good.x.copy(), good.y.copy()
    x[200:206], y[200:206] = x[200], y[200]
    path = place_lap(circuit, replace(good, x=x, y=y))
    clean = place_lap(circuit, good)
    assert np.max(np.abs(path.progress_m - clean.progress_m)) < 6


def test_lap_without_positions_still_gets_progress_from_speed(circuit: Circuit) -> None:
    good = lap()
    path = place_lap(circuit, replace(good, x=good.x * 0, y=good.y * 0))
    assert path.progress_m[-1] == pytest.approx(circuit.length_m)
    assert not path.lateral_m.any()


def test_crossover_keeps_its_two_levels_apart() -> None:
    """A figure of eight: both branches pass through the middle, half a lap apart."""
    n = 500
    f = np.linspace(0, 1, n)
    x, y = np.sin(2 * np.pi * f) * 6000, np.sin(4 * np.pi * f) * 3000
    length = float(np.sum(np.hypot(np.diff(x), np.diff(y)))) / 10
    d = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y))))) / 10
    grid = np.linspace(0, d[-1], n)
    base = lap()
    one = replace(
        base,
        distance_m=grid,
        time_s=grid / 60,
        x=np.interp(grid, d, x),
        y=np.interp(grid, d, y),
        z=np.interp(grid, d, np.cos(2 * np.pi * f) * 40),
    )
    c = build_circuit([one] * 4)
    path = place_lap(c, one)
    assert c.length_m == pytest.approx(length, rel=0.01)
    assert np.max(np.abs(path.progress_m - grid / grid[-1] * c.length_m)) < 15
    assert {k.direction for k in c.corners} == {"left", "right"}


def test_find_corners_on_a_straight_or_a_plain_circle_finds_none() -> None:
    assert find_corners(np.zeros(100), 4.0) == ()
    assert find_corners(np.full(100, 1 / 60), 4.0) == ()  # no straight to start from


def test_nearby_bends_the_same_way_merge_and_slight_kinks_are_ignored() -> None:
    k = np.zeros(300)
    k[50:60] = k[62:72] = 1 / 80  # 8 m apart: one corner
    k[150:153] = -1 / 80  # about 9 degrees: not a corner
    corners = find_corners(k, 4.0)
    assert [(c.number, c.direction) for c in corners] == [(1, "left")]


def test_a_double_apex_is_two_corners_and_a_long_steady_bend_is_one() -> None:
    k = np.zeros(400)
    k[50:70] = 1 / 60
    k[70:80] = 1 / 250  # opens out without ever going straight
    k[80:100] = 1 / 60
    k[200:240] = 1 / 90
    corners = find_corners(k, 4.0)
    assert [c.number for c in corners] == [1, 2, 3]
    assert corners[0].end_m < corners[1].start_m
