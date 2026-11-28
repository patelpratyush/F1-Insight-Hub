import numpy as np
import pytest
from f1_core.telemetry.delta import align_pair, delta_time
from f1_core.telemetry.resample import RawLap, ResampledLap, resample_lap


def lap(speed: float = 200.0, seconds: float = 80.0, n: int = 200) -> ResampledLap:
    return resample_lap(
        RawLap(
            t_s=np.linspace(0, seconds, n),
            speed_kph=np.full(n, speed),
            throttle_pct=np.full(n, 100.0),
            brake=np.zeros(n, dtype=bool),
            gear=np.full(n, 7, dtype=np.int64),
            rpm=np.full(n, 11000.0),
            x=np.linspace(0, 1000, n),
            y=np.zeros(n),
            lap_time_ms=int(seconds * 1000),
        )
    )


def test_equal_laps_have_zero_delta() -> None:
    assert np.allclose(delta_time(lap(), lap()), 0.0)


def test_faster_a_gives_positive_delta_growing_along_lap() -> None:
    a, b = lap(speed=220.0), lap(speed=200.0)
    d = delta_time(a, b)
    assert d[-1] > 0
    assert np.all(np.diff(d) >= -1e-9)
    distance = min(a.distance_m[-1], b.distance_m[-1])
    assert d[-1] == pytest.approx(distance / (200 / 3.6) - distance / (220 / 3.6), rel=0.01)


def test_align_pair_truncates_to_shorter_and_flags() -> None:
    flying, pit_out = lap(seconds=80.0), lap(seconds=60.0)
    a, b, truncated = align_pair(flying, pit_out)
    assert truncated is True
    assert a.distance_m[-1] <= b.distance_m[-1] + 1e-9
    assert len(a.distance_m) == len(a.speed_kph) == len(a.gear) == len(a.brake)
    assert a.quality == flying.quality and a.lap_time_ms == flying.lap_time_ms
    assert np.all(np.isfinite(delta_time(a, b)))


def test_align_pair_same_length_is_not_truncated() -> None:
    a, b, truncated = align_pair(lap(), lap())
    assert truncated is False
    assert len(a.distance_m) == len(b.distance_m) == 500


def test_delta_is_finite_for_degraded_input() -> None:
    raw_lap = lap()
    gappy = RawLap(
        t_s=np.concatenate((np.linspace(0, 40, 100), np.linspace(46, 86, 100))),
        speed_kph=np.full(200, 190.0),
        throttle_pct=np.full(200, 100.0),
        brake=np.zeros(200, dtype=bool),
        gear=np.full(200, 7, dtype=np.int64),
        rpm=np.full(200, 11000.0),
        x=np.linspace(0, 1000, 200),
        y=np.zeros(200),
        lap_time_ms=None,
    )
    degraded = resample_lap(gappy)
    assert degraded.quality == "degraded"
    assert np.all(np.isfinite(delta_time(raw_lap, degraded)))


def test_full_laps_with_integration_drift_are_stretched_not_truncated() -> None:
    # Real OpenF1 data (~3.7 Hz) integrates each full lap to a slightly different length
    # (Bahrain 2024 Q: 5329 m vs 5358 m). Same track, so stretch b onto a's distance axis.
    a_lap = lap(speed=200.0, seconds=89.165)
    b_lap = lap(speed=199.0, seconds=89.179)  # 0.5% shorter by integration, 14 ms slower
    a, b, truncated = align_pair(a_lap, b_lap)
    assert truncated is False
    assert b.distance_m[-1] == pytest.approx(a.distance_m[-1])
    assert delta_time(a, b)[-1] == pytest.approx(0.014, abs=1e-6)
    assert b.time_s[-1] == pytest.approx(b_lap.time_s[-1])  # times are untouched


def test_lengths_beyond_tolerance_are_still_truncated() -> None:
    *_, truncated = align_pair(lap(seconds=80.0), lap(seconds=76.0))  # 5% shorter
    assert truncated is True
