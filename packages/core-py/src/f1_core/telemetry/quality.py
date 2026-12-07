from collections.abc import Iterable

from f1_core.telemetry.resample import Quality, ResampledLap


def summarize_quality(laps: Iterable[ResampledLap]) -> Quality:
    """Worst quality among the laps; no laps is "good"."""
    return "degraded" if any(lap.quality == "degraded" for lap in laps) else "good"
