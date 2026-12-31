"""Compare two laps corner by corner, using only what the telemetry can support.

Speed and pedals arrive about 3.7 times a second, so a braking point is only known to within the
distance the car covers between samples. Differences smaller than that are reported as "too close to
call", never as a finding.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from f1_core.telemetry.circuit import Circuit, Corner, LapPath
from f1_core.telemetry.resample import F, ResampledLap

SAMPLE_S = 0.27  # the feed's typical spacing
THROTTLE_ON_PCT = 50.0
FULL_THROTTLE_PCT = 95.0
SPEED_NOISE_KPH = 3.0
TIME_NOISE_S = 0.04  # position timing wanders by about this much between corners
LINKED_M = 190.0
LINKED_RISE_KPH = 14.0
FROZEN_M = 45.0  # speed and position disagree by this much within one corner: the data is stuck
SMALL_BRAKE_GAP_S = 0.35  # a flicker shorter than this doesn't end a braking phase


@dataclass(frozen=True)
class CornerLap:
    """One car through one corner. Distances are along the circuit's reference line, metres."""

    entry_kph: float  # at the start of the bend
    min_kph: float
    min_at_m: float
    exit_kph: float  # at the end of the bend
    gear_at_min: int
    brake_start_m: float | None  # None: no braking seen for this corner
    brake_s: float | None
    throttle_on_m: float | None  # first at least half throttle after the slowest point
    full_throttle_m: float | None
    time_s: float  # through the corner's whole zone, see CornerComparison
    resolution_m: float  # how far the car travels between samples at the braking point


@dataclass(frozen=True)
class CornerComparison:
    """A corner, or a chicane's linked corners, and the road that belongs to it: from the top speed
    before to the top speed after. The zones tile the lap, so the time differences add up to it."""

    corners: tuple[Corner, ...]
    zone_start_m: float
    zone_end_m: float
    a: CornerLap
    b: CornerLap
    delta_s: float  # time_b - time_a through the zone; positive means a was quicker here
    reliable: bool  # False when either lap's data is stuck or missing here
    notes: tuple[str, ...]


@dataclass(frozen=True)
class _Trace:
    s: F
    t: F
    speed: F
    throttle: F
    brake: np.ndarray
    gear: np.ndarray

    def at(self, channel: F, s: float) -> float:
        return float(np.interp(s, self.s, channel))


def _trace(lap: ResampledLap, path: LapPath) -> _Trace:
    return _Trace(
        s=path.progress_m,
        t=path.time_s,
        speed=lap.speed_kph,
        throttle=lap.throttle_pct,
        brake=lap.brake,
        gear=lap.gear,
    )


def _groups(corners: Sequence[Corner], a: _Trace, b: _Trace) -> tuple[list[list[Corner]], F]:
    """Corners taken as one movement (a chicane) belong together: there is no straight between them
    to split the time on. Also returns the boundaries between groups, where the cars are fastest."""
    groups = [[corners[0]]]
    edges: list[float] = []
    for here, following in pairwise(corners):
        grid = np.linspace(here.apex_m, max(following.apex_m, here.apex_m + 1.0), 80)
        both = (np.interp(grid, a.s, a.speed) + np.interp(grid, b.s, b.speed)) / 2
        rise = float(both.max() - max(both[0], both[-1]))
        if following.apex_m - here.apex_m < LINKED_M and rise < LINKED_RISE_KPH:
            groups[-1].append(following)
            continue
        if rise < 1.0:  # faster and faster (or slower and slower): split half way instead
            edges.append((here.end_m + following.start_m) / 2)
        else:
            edges.append(float(grid[int(np.argmax(both))]))
        groups.append([following])
    return groups, np.array(edges)


def _braking(tr: _Trace, zone_start: float, slowest: float) -> tuple[float, float] | None:
    """Start (m) and duration (s) of the braking that leads to the slowest point: the last brake
    application there, joined across flickers."""
    inside = np.flatnonzero((tr.s >= zone_start) & (tr.s <= slowest + 15.0) & tr.brake)
    if len(inside) == 0:
        return None
    first = last = int(inside[-1])
    for i in inside[-2::-1]:
        if tr.t[first] - tr.t[i] > SMALL_BRAKE_GAP_S:
            break
        first = int(i)
    after = np.flatnonzero(~tr.brake[last:])
    end = last + int(after[0]) if len(after) else len(tr.t) - 1
    return float(tr.s[first]), float(tr.t[end] - tr.t[first])


def _measure(
    tr: _Trace, corners: Sequence[Corner], zone_start: float, zone_end: float
) -> CornerLap:
    start = min(corners[0].start_m, corners[0].apex_m)
    end = max(corners[-1].end_m, corners[-1].apex_m)
    bend = np.flatnonzero((tr.s >= max(zone_start, start - 30)) & (tr.s <= min(zone_end, end + 30)))
    if len(bend) == 0:
        bend = np.array([int(np.argmin(np.abs(tr.s - corners[0].apex_m)))])
    low = int(bend[int(np.argmin(tr.speed[bend]))])
    slowest = float(tr.s[low])
    braking = _braking(tr, zone_start, slowest)

    def first_after(level: float) -> float | None:
        later = np.flatnonzero((tr.s >= slowest) & (tr.s <= zone_end) & (tr.throttle >= level))
        return float(tr.s[later[0]]) if len(later) else None

    at_brake = braking[0] if braking else start
    return CornerLap(
        entry_kph=tr.at(tr.speed, start),
        min_kph=float(tr.speed[low]),
        min_at_m=slowest,
        exit_kph=tr.at(tr.speed, min(end, zone_end)),
        gear_at_min=int(tr.gear[low]),
        brake_start_m=braking[0] if braking else None,
        brake_s=braking[1] if braking else None,
        throttle_on_m=first_after(THROTTLE_ON_PCT),
        full_throttle_m=first_after(FULL_THROTTLE_PCT),
        time_s=tr.at(tr.t, zone_end) - tr.at(tr.t, zone_start),
        resolution_m=tr.at(tr.speed, at_brake) / 3.6 * SAMPLE_S,
    )


def _notes(a: CornerLap, b: CornerLap, delta: float, name_a: str, name_b: str) -> tuple[str, ...]:
    out: list[str] = []
    resolution = max(a.resolution_m, b.resolution_m)
    if a.brake_start_m is not None and b.brake_start_m is not None:
        later = b.brake_start_m - a.brake_start_m
        if abs(later) > resolution:
            who, other = (name_b, name_a) if later > 0 else (name_a, name_b)
            out.append(f"{who} brakes about {abs(later):.0f} m later than {other}.")
        else:
            out.append(
                f"Braking points are too close to call: samples are {resolution:.0f} m apart."
            )
    elif (a.brake_start_m is None) != (b.brake_start_m is None):
        who = name_a if a.brake_start_m is not None else name_b
        out.append(f"Only {who} touches the brake.")
    for attribute, words in (("min_kph", "at the slowest point"), ("exit_kph", "leaving the bend")):
        gap = getattr(b, attribute) - getattr(a, attribute)
        if abs(gap) >= SPEED_NOISE_KPH:
            who = name_b if gap > 0 else name_a
            out.append(f"{who} carries {abs(gap):.0f} km/h more {words}.")
    if a.full_throttle_m is not None and b.full_throttle_m is not None:
        sooner = b.full_throttle_m - a.full_throttle_m
        if abs(sooner) > resolution:
            who = name_a if sooner > 0 else name_b
            out.append(f"{who} is back at full throttle about {abs(sooner):.0f} m sooner.")
    if abs(delta) >= TIME_NOISE_S:
        who = name_a if delta > 0 else name_b
        out.append(f"{who} gains {abs(delta):.2f} s from here to the next corner.")
    else:
        out.append("The time difference here is too small to call.")
    return tuple(out)


def compare_corners(
    circuit: Circuit,
    lap_a: ResampledLap,
    path_a: LapPath,
    lap_b: ResampledLap,
    path_b: LapPath,
    names: tuple[str, str] = ("A", "B"),
) -> tuple[CornerComparison, ...]:
    a, b = _trace(lap_a, path_a), _trace(lap_b, path_b)
    reach = min(float(a.s[-1]), float(b.s[-1]), circuit.length_m)
    corners = [c for c in circuit.corners if c.apex_m <= reach]
    if not corners:
        return ()
    groups, inner = _groups(corners, a, b)
    edges = [0.0, *inner.tolist(), reach]
    out = []
    for group, start, end in zip(groups, edges, edges[1:], strict=False):
        ca, cb = _measure(a, group, start, end), _measure(b, group, start, end)
        delta = cb.time_s - ca.time_s
        stuck = [
            name
            for name, path in zip(names, (path_a, path_b), strict=True)
            if _stuck(path, start, end)
        ]
        notes = (
            (f"{' and '.join(stuck)} has frozen data here, so this corner can't be compared.",)
            if stuck
            else _notes(ca, cb, delta, *names)
        )
        out.append(CornerComparison(tuple(group), start, end, ca, cb, delta, not stuck, notes))
    return tuple(out)


def _stuck(path: LapPath, start: float, end: float) -> bool:
    inside = path.correction_m[(path.progress_m >= start) & (path.progress_m <= end)]
    return len(inside) < 2 or float(np.ptp(inside)) > FROZEN_M
