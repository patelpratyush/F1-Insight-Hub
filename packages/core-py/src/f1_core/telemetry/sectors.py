"""Lap validity and timing-screen sector colours for a finished session."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

from f1_core.live.state import SectorColor, Sectors, SectorTimes


@dataclass(frozen=True)
class LapSummary:
    driver_ref: str
    lap_number: int
    lap_time_ms: int | None
    s1_ms: int | None
    s2_ms: int | None
    s3_ms: int | None
    is_pit_in: bool
    is_pit_out: bool
    deleted: bool
    compound: str | None

    @property
    def sectors_ms(self) -> SectorTimes:
        return (self.s1_ms, self.s2_ms, self.s3_ms)


def is_valid_lap(l: LapSummary) -> bool:  # noqa: E741 - name fixed by the plan's interface
    return l.lap_time_ms is not None and not (l.deleted or l.is_pit_in or l.is_pit_out)


def color_sectors(laps: list[LapSummary]) -> dict[tuple[str, int], Sectors]:
    """Purple: overall best among valid laps. Green: driver's personal best so far. Yellow:
    otherwise. "none": no time, or no personal best yet. Only valid laps set bests; invalid
    laps are still coloured against the bests that exist."""
    valid = [lap for lap in laps if is_valid_lap(lap)]
    overall = [_min(lap.sectors_ms[i] for lap in valid) for i in range(3)]
    personal: dict[str, list[int | None]] = {}
    out: dict[tuple[str, int], Sectors] = {}
    for lap in sorted(laps, key=lambda lap: lap.lap_number):
        pb = personal.setdefault(lap.driver_ref, [None, None, None])
        ok = is_valid_lap(lap)
        colors: list[SectorColor] = []
        for i, t in enumerate(lap.sectors_ms):
            if ok and t is not None and (pb[i] is None or t <= cast(int, pb[i])):
                pb[i] = t
            colors.append(_color(t, pb[i], overall[i]))
        out[(lap.driver_ref, lap.lap_number)] = (colors[0], colors[1], colors[2])
    return out


def _min(values: Iterable[int | None]) -> int | None:
    return min((v for v in values if v is not None), default=None)


def _color(t: int | None, pb: int | None, best: int | None) -> SectorColor:
    if t is None or pb is None:
        return "none"
    if best is not None and t <= best:
        return "purple"
    return "green" if t <= pb else "yellow"
