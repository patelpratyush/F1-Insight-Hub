"""Align two resampled laps on a shared distance range and compute delta time."""

from dataclasses import fields, replace

import numpy as np

from f1_core.telemetry.resample import F, ResampledLap


def align_pair(a: ResampledLap, b: ResampledLap) -> tuple[ResampledLap, ResampledLap, bool]:
    """Crop both laps to the shorter distance; the flag says whether lengths really differed."""
    limit = float(min(a.distance_m[-1], b.distance_m[-1]))
    truncated = not np.isclose(a.distance_m[-1], b.distance_m[-1], rtol=0.005)
    return _crop(a, limit), _crop(b, limit), bool(truncated)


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
