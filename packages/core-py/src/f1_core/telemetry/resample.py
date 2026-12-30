"""Resample one lap of car telemetry onto an evenly spaced distance axis (metres)."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

F = NDArray[np.float64]
Quality = Literal["good", "degraded"]

MAX_DROPPED_FRACTION = 0.05
MAX_GAP_S = 2.0  # OpenF1 ~3.7 Hz jitter reaches ~1.1 s in normal laps; above 2 s is a dropout


@dataclass(frozen=True)
class RawLap:
    t_s: F
    speed_kph: F
    throttle_pct: F
    brake: NDArray[np.bool_]
    gear: NDArray[np.int64]
    rpm: F
    x: F
    y: F
    lap_time_ms: int | None
    z: F | None = None  # elevation, where the source has it


@dataclass(frozen=True)
class ResampledLap:
    distance_m: F
    time_s: F
    speed_kph: F
    throttle_pct: F
    brake: NDArray[np.bool_]
    gear: NDArray[np.int64]
    rpm: F
    x: F
    y: F
    lap_time_ms: int | None
    quality: Quality
    z: F | None = None


def resample_lap(raw: RawLap, n_points: int = 500) -> ResampledLap:
    if n_points < 2:
        raise ValueError("n_points must be at least 2")
    if len(raw.t_s) < 2:
        raise ValueError("lap needs at least two samples")
    order = np.argsort(raw.t_s, kind="stable")
    t_sorted = raw.t_s[order]
    finite = np.isfinite(t_sorted) & np.isfinite(raw.speed_kph[order])
    order, t_sorted = order[finite], t_sorted[finite]
    if len(order) < 2:
        raise ValueError("lap needs at least two finite samples")
    idx = order[np.concatenate(([True], np.diff(t_sorted) > 0))]
    dropped = 1 - len(idx) / len(raw.t_s)
    if len(idx) < 2:
        raise ValueError("lap needs at least two distinct timestamps")
    t = raw.t_s[idx]
    # Gap judged before the distance filter so a car standing still is not read as missing data.
    gap = float(np.max(np.diff(t))) > MAX_GAP_S
    v_ms = raw.speed_kph[idx] / 3.6
    dist = np.concatenate(([0.0], np.cumsum(0.5 * (v_ms[1:] + v_ms[:-1]) * np.diff(t))))
    strictly = np.concatenate(([True], np.diff(dist) > 1e-9))
    t, dist, idx = t[strictly], dist[strictly], idx[strictly]
    if len(dist) < 2:
        raise ValueError("lap has no distance travelled")
    grid = np.linspace(0, dist[-1], n_points)

    def lerp(ch: F) -> F:
        return np.interp(grid, dist, ch[idx])

    gear_idx = np.searchsorted(dist, grid, side="right").clip(1, len(dist)) - 1
    degraded = dropped > MAX_DROPPED_FRACTION or gap
    return ResampledLap(
        distance_m=grid,
        time_s=np.interp(grid, dist, t - t[0]),
        speed_kph=lerp(raw.speed_kph),
        throttle_pct=lerp(raw.throttle_pct),
        brake=lerp(raw.brake.astype(np.float64)) >= 0.5,
        gear=raw.gear[idx][gear_idx],
        rpm=lerp(raw.rpm),
        x=lerp(raw.x),
        y=lerp(raw.y),
        lap_time_ms=raw.lap_time_ms,
        quality="degraded" if degraded else "good",
        z=None if raw.z is None else lerp(raw.z),
    )
