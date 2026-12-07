from dataclasses import replace

import numpy as np
from f1_core.telemetry.quality import summarize_quality
from f1_core.telemetry.resample import RawLap, resample_lap

N = 50
GOOD = resample_lap(
    RawLap(
        t_s=np.linspace(0, 10, N),
        speed_kph=np.full(N, 100.0),
        throttle_pct=np.zeros(N),
        brake=np.zeros(N, dtype=bool),
        gear=np.full(N, 3, dtype=np.int64),
        rpm=np.full(N, 9000.0),
        x=np.zeros(N),
        y=np.zeros(N),
        lap_time_ms=None,
    )
)
DEGRADED = replace(GOOD, quality="degraded")


def test_all_good_is_good() -> None:
    assert summarize_quality([GOOD, GOOD]) == "good"


def test_worst_input_wins() -> None:
    assert summarize_quality([GOOD, DEGRADED]) == "degraded"


def test_no_laps_is_good() -> None:
    assert summarize_quality([]) == "good"
