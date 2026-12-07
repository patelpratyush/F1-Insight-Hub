import numpy as np
import pytest
from f1_core.telemetry.resample import RawLap, resample_lap


def make_raw(n: int = 200, speed: float = 200.0, with_dup: bool = False) -> RawLap:
    t = np.linspace(0, 80, n)
    if with_dup:
        t[50] = t[49]
    return RawLap(
        t_s=t,
        speed_kph=np.full(n, speed),
        throttle_pct=np.full(n, 100.0),
        brake=np.zeros(n, dtype=bool),
        gear=np.full(n, 7, dtype=np.int64),
        rpm=np.full(n, 11000.0),
        x=np.linspace(0, 1000, n),
        y=np.zeros(n),
        lap_time_ms=80000,
    )


def test_constant_speed_distance_matches_integral() -> None:
    out = resample_lap(make_raw())
    expected = 200.0 / 3.6 * 80
    assert out.distance_m[-1] == pytest.approx(expected, rel=0.01)
    assert len(out.distance_m) == 500
    assert out.quality == "good"
    assert out.time_s[-1] == pytest.approx(80.0)
    assert out.lap_time_ms == 80000


def test_distance_axis_is_strictly_monotonic_even_with_duplicate_timestamps() -> None:
    out = resample_lap(make_raw(with_dup=True))
    assert np.all(np.diff(out.distance_m) > 0)


def test_out_of_order_timestamps_are_sorted_into_a_monotonic_axis() -> None:
    raw = make_raw()
    raw.t_s[[10, 11]] = raw.t_s[[11, 10]]
    out = resample_lap(raw)
    assert np.all(np.diff(out.distance_m) > 0)
    assert np.all(np.diff(out.time_s) > 0)


def test_many_duplicates_mark_degraded() -> None:
    raw = make_raw()
    raw.t_s[1:21] = raw.t_s[0]  # 10% of samples share a timestamp
    out = resample_lap(raw)
    assert out.quality == "degraded"
    assert np.all(np.diff(out.distance_m) > 0)


def test_non_finite_samples_are_dropped() -> None:
    raw = make_raw()
    raw.speed_kph[30] = np.nan
    out = resample_lap(raw)
    assert np.all(np.isfinite(out.distance_m))
    assert np.all(np.isfinite(out.speed_kph))


def test_large_time_gap_marks_degraded() -> None:
    raw = make_raw()
    raw.t_s[100:] += 5.0
    assert resample_lap(raw).quality == "degraded"


def test_empty_lap_raises_value_error() -> None:
    with pytest.raises(ValueError):
        resample_lap(make_raw(n=1))


def test_stationary_lap_raises_value_error() -> None:
    with pytest.raises(ValueError):
        resample_lap(make_raw(speed=0.0))


def test_too_few_points_raises_value_error() -> None:
    with pytest.raises(ValueError):
        resample_lap(make_raw(), n_points=1)


def test_brake_channel_stays_boolean() -> None:
    raw = make_raw()
    raw.brake[20:40] = True
    out = resample_lap(raw)
    assert out.brake.dtype == bool
    assert out.brake.any() and not out.brake.all()


def test_gear_is_forward_filled_integers() -> None:
    raw = make_raw()
    raw.gear[100:] = 8
    out = resample_lap(raw)
    assert out.gear.dtype == np.int64
    assert set(out.gear.tolist()) == {7, 8}
    assert np.all(np.diff(out.gear) >= 0)


@pytest.mark.parametrize("bad_t", [np.nan, 5.0])
def test_lap_without_two_usable_timestamps_raises(bad_t: float) -> None:
    raw = make_raw()
    raw.t_s[:] = bad_t
    with pytest.raises(ValueError):
        resample_lap(raw)


def test_normal_openf1_sampling_jitter_is_good() -> None:
    # OpenF1 car_data (~3.7 Hz) has gaps up to ~1.1 s in normal laps (Bahrain 2024 Q: max
    # 1.12 s over 167 laps, none above 2 s); only real dropouts should mark a lap degraded.
    raw = make_raw()
    raw.t_s[100:] += 1.1
    assert resample_lap(raw).quality == "good"
