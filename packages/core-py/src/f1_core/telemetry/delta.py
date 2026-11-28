"""Align two resampled laps on a shared distance range and compute delta time."""

from dataclasses import fields, replace

import numpy as np

from f1_core.telemetry.resample import F, ResampledLap

# Two full laps of the same track integrate (speed x time) to lengths a little apart, more so at
# OpenF1's ~3.7 Hz sampling. Within this tolerance they are the same lap: stretch b onto a's
# distance axis. Beyond it (e.g. a lap that stops short) crop to the shorter and flag it.
FULL_LAP_TOLERANCE = 0.03


def align_pair(a: ResampledLap, b: ResampledLap) -> tuple[ResampledLap, ResampledLap, bool]:
    la, lb = float(a.distance_m[-1]), float(b.distance_m[-1])
    if abs(la - lb) <= FULL_LAP_TOLERANCE * max(la, lb):
        return a, replace(b, distance_m=b.distance_m * (la / lb)), False
    limit = min(la, lb)
    return _crop(a, limit), _crop(b, limit), True


def _crop(lap: ResampledLap, limit: float) -> ResampledLap:
    mask = lap.distance_m <= limit + 1e-9
    arrays = {
        f.name: getattr(lap, f.name)[mask]
        for f in fields(lap)
        if isinstance(getattr(lap, f.name), np.ndarray)
    }
    return replace(lap, **arrays)


def delta_time(a: ResampledLap, b: ResampledLap) -> F:
    """time_b(d) - time_a(d) in seconds over the shared distance; positive means `a` is ahead."""
    n = min(len(a.distance_m), len(b.distance_m))
    grid = np.linspace(0, min(a.distance_m[-1], b.distance_m[-1]), n)
    return np.interp(grid, b.distance_m, b.time_s) - np.interp(grid, a.distance_m, a.time_s)
