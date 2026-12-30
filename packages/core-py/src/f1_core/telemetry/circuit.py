"""Reconstruct a circuit's shape from many laps of car positions, and place a lap on it.

The timing feed samples each car's position about four times a second, so one lap is a coarse
polyline. Many laps sampled at different moments, averaged across the track, give a smooth and
repeatable reference line. It follows where cars actually drove: it is not a surveyed centre line,
and its length is a little shorter than the official lap for the same reason racing lines are.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from f1_core.telemetry.delta import FULL_LAP_TOLERANCE
from f1_core.telemetry.resample import F, ResampledLap

STEP_M = 4.0
MAX_LAPS = 40
MIN_LAPS = 3
# The feed's unit is a tenth of a metre. It is checked against speed integrated over time rather
# than trusted: a circuit whose measured scale is further off than this keeps the measured one.
NOMINAL_SCALE = 0.1
SCALE_TOLERANCE = 0.03
SMOOTH_M = 7.0
CURVATURE_SMOOTH_M = 9.0
CORNER_RADIUS_M = 300.0
CORNER_MIN_TURN_DEG = 17.0
CORNER_MERGE_GAP_M = 16.0
DOUBLE_APEX_DIP = 0.55  # how far the bend has to open, against its slacker half, to be two corners
# The position feed runs a few hundredths of a second off the timing loop: a few metres at speed.
LINE_TOLERANCE_M = 25.0
SEARCH_FRACTION = 0.03  # how far along the lap to look for the nearest point; keeps bridges apart


@dataclass(frozen=True)
class Corner:
    """A bend found from the line's curvature. Numbers count from the start line and are not the
    circuit's official turn numbers."""

    number: int
    start_m: float
    apex_m: float
    end_m: float
    direction: Literal["left", "right"]
    turn_deg: float
    radius_m: float


@dataclass(frozen=True)
class Circuit:
    length_m: float
    driven_m: float  # the same lap measured as speed over time; what telemetry distances add up to
    step_m: float
    s_m: F
    x_m: F
    y_m: F
    z_m: F | None
    curvature: F  # 1/m, positive to the left
    spread_m: float  # typical sideways scatter of laps about the line
    laps_used: int
    metres_per_unit: float
    origin: tuple[float, float, float]  # subtracted from positions (metres), so 0,0 is the middle
    corners: tuple[Corner, ...]


def _smooth(v: F, sigma: float) -> F:
    """Gaussian smoothing round a closed loop."""
    if sigma <= 0:
        return v
    freq = np.fft.rfftfreq(len(v))
    out: F = np.fft.irfft(np.fft.rfft(v) * np.exp(-2 * (np.pi * freq * sigma) ** 2), n=len(v))
    return out


def _loop(x: F, y: F, z: F | None, step: float) -> tuple[F, F, F | None, float]:
    """Resample a closed polyline at even arc length. Returns its true length too."""
    px, py = np.append(x, x[0]), np.append(y, y[0])
    seg = np.hypot(np.diff(px), np.diff(py))
    s = np.concatenate(([0.0], np.cumsum(seg)))
    length = float(s[-1])
    n = max(8, round(length / step))
    at = np.arange(n) * length / n
    return (
        np.interp(at, s, px),
        np.interp(at, s, py),
        None if z is None else np.interp(at, s, np.append(z, z[0])),
        length,
    )


def _dense(lap: ResampledLap, scale: float) -> tuple[F, F, F | None]:
    n = len(lap.x) * 4
    old, new = np.linspace(0, 1, len(lap.x)), np.linspace(0, 1, n)
    z = None if lap.z is None else np.interp(new, old, lap.z * scale)
    return np.interp(new, old, lap.x * scale), np.interp(new, old, lap.y * scale), z


def _nearest(px: F, py: F, x: F, y: F) -> np.ndarray:
    """For each point (px, py), the index of the nearest of (x, y) at about the same fraction of the
    lap. Looking only nearby in lap order is what keeps a crossover's two levels apart."""
    n, m = len(px), len(x)
    reach = max(3, round(m * SEARCH_FRACTION))
    centre = np.round(np.arange(n) / max(1, n - 1) * (m - 1)).astype(np.int64)
    window = (centre[:, None] + np.arange(-reach, reach + 1)[None, :]) % m
    d2 = (x[window] - px[:, None]) ** 2 + (y[window] - py[:, None]) ** 2
    out: np.ndarray = window[np.arange(n), np.argmin(d2, axis=1)]
    return out


def _follow(px: F, py: F, circuit: "Circuit", rolled: F) -> np.ndarray:
    """The nearest station for each point in turn, expecting the car a little further on than last
    time. Following it like this copes with laps whose distance drifts or stops short."""
    m, step = len(circuit.x_m), circuit.step_m
    reach = max(3, round(m * SEARCH_FRACTION))
    around = np.arange(-reach, reach + 1)
    out = np.empty(len(px), dtype=np.int64)
    ahead = 0.0
    for k in range(len(px)):
        window = (round((rolled[k] + ahead) / step) + around) % m
        out[k] = window[
            np.argmin((circuit.x_m[window] - px[k]) ** 2 + (circuit.y_m[window] - py[k]) ** 2)
        ]
        off = (out[k] * step - rolled[k] - ahead + m * step / 2) % (m * step) - m * step / 2
        ahead += 0.2 * off  # ease towards it, so one stray position can't lose the car
    return out


def _has_position(lap: ResampledLap) -> bool:
    return bool(np.ptp(lap.x) > 0 and np.ptp(lap.y) > 0 and np.all(np.isfinite(lap.x + lap.y)))


def metres_per_unit(laps: Sequence[ResampledLap]) -> float:
    """Distance from speed over time, divided by the length of the position trace."""
    ratios = [
        float(lap.distance_m[-1] / np.sum(np.hypot(np.diff(lap.x), np.diff(lap.y)))) for lap in laps
    ]
    measured = float(np.median(ratios))
    return NOMINAL_SCALE if abs(measured / NOMINAL_SCALE - 1) <= SCALE_TOLERANCE else measured


def build_circuit(laps: Sequence[ResampledLap], step_m: float = STEP_M) -> Circuit:
    """Raises ValueError when there are too few usable laps to draw an honest line."""
    usable = [lap for lap in laps if _has_position(lap)]
    good = [lap for lap in usable if lap.quality == "good"]
    usable = good if len(good) >= MIN_LAPS else usable
    if usable:
        typical = float(np.median([lap.distance_m[-1] for lap in usable]))
        usable = [lap for lap in usable if abs(lap.distance_m[-1] / typical - 1) <= 0.03]
    if len(usable) < MIN_LAPS:
        raise ValueError(f"need at least {MIN_LAPS} full laps with positions, have {len(usable)}")
    usable.sort(key=lambda lap: float(lap.time_s[-1]))
    usable = usable[:MAX_LAPS]
    scale = metres_per_unit(usable)
    traces = [_dense(lap, scale) for lap in usable]
    has_z = all(z is not None and np.ptp(z) > 0 for _, _, z in traces)

    x, y, z, _ = _loop(traces[0][0], traces[0][1], traces[0][2] if has_z else None, step_m)
    offsets = np.zeros((len(traces), len(x)))
    for _ in range(3):
        near = [_nearest(x, y, tx, ty) for tx, ty, _ in traces]
        nx = np.median([t[0][i] for t, i in zip(traces, near, strict=True)], axis=0)
        ny = np.median([t[1][i] for t, i in zip(traces, near, strict=True)], axis=0)
        offsets = np.array(
            [np.hypot(t[0][i] - nx, t[1][i] - ny) for t, i in zip(traces, near, strict=True)]
        )
        nz = (
            np.median([t[2][i] for t, i in zip(traces, near, strict=True) if t[2] is not None], 0)
            if has_z
            else None
        )
        sigma = SMOOTH_M / step_m
        x, y, z, _ = _loop(
            _smooth(nx, sigma),
            _smooth(ny, sigma),
            None if nz is None else _smooth(nz, 4 * sigma),
            step_m,
        )

    # Put station 0 where laps start: the timing line.
    sx = float(np.median([t[0][0] for t in traces]))
    sy = float(np.median([t[1][0] for t in traces]))
    first = int(np.argmin((x - sx) ** 2 + (y - sy) ** 2))
    x, y = np.roll(x, -first), np.roll(y, -first)
    z = None if z is None else np.roll(z, -first)
    x, y, z, length = _loop(x, y, z, step_m)
    step = length / len(x)
    origin = (
        float((x.max() + x.min()) / 2),
        float((y.max() + y.min()) / 2),
        0.0 if z is None else float(z.min()),
    )
    curvature = _curvature(x, y, step)
    s: F = np.arange(len(x), dtype=np.float64) * step
    return Circuit(
        length_m=length,
        driven_m=float(np.median([lap.distance_m[-1] for lap in usable])),
        step_m=step,
        s_m=s,
        x_m=x - origin[0],
        y_m=y - origin[1],
        z_m=None if z is None else z - origin[2],
        curvature=curvature,
        spread_m=float(np.median(offsets)),
        laps_used=len(usable),
        metres_per_unit=scale,
        origin=origin,
        corners=find_corners(curvature, step),
    )


def _curvature(x: F, y: F, step: float) -> F:
    sigma = CURVATURE_SMOOTH_M / step
    dx, dy = np.roll(x, -1) - np.roll(x, 1), np.roll(y, -1) - np.roll(y, 1)
    heading = np.arctan2(dy, dx)
    turn = np.roll(heading, -1) - np.roll(heading, 1)
    turn = (turn + np.pi) % (2 * np.pi) - np.pi
    return _smooth(turn / (2 * step), sigma)


def _split_double_apexes(runs: list[list[int]], k: F, step: float) -> list[list[int]]:
    """Two corners the same way with no straight between them: the line opens out and tightens
    again. Both halves have to turn the car enough to be a corner, or it stays one."""
    out: list[list[int]] = []
    todo = list(reversed(runs))
    while todo:
        start, end, sign = todo.pop()
        inside = k[start : end + 1]
        # The tightest bend before each sample, the tightest after it, and the slacker of the two.
        before = np.maximum.accumulate(inside)
        after = np.maximum.accumulate(inside[::-1])[::-1]
        opened = inside / np.minimum(before, after)
        cut = int(np.argmin(opened)) if len(inside) > 2 else 0
        halves = float(np.sum(inside[:cut])), float(np.sum(inside[cut:]))
        turns = np.degrees(min(halves) * step) >= CORNER_MIN_TURN_DEG
        lasts = float(np.sum(opened < DOUBLE_APEX_DIP)) * step > CORNER_MERGE_GAP_M
        if cut and turns and lasts:
            todo += [[start + cut, end, sign], [start, start + cut - 1, sign]]
        else:
            out.append([start, end, sign])
    return out


def find_corners(curvature: F, step: float) -> tuple[Corner, ...]:
    """Runs tighter than CORNER_RADIUS_M that turn the car by at least CORNER_MIN_TURN_DEG."""
    n = len(curvature)
    bend = np.where(np.abs(curvature) > 1 / CORNER_RADIUS_M, np.sign(curvature), 0).astype(int)
    if not bend.any():
        return ()
    straight = np.flatnonzero(bend == 0)
    if len(straight) == 0:
        return ()
    # Walk the loop from a straight, so no corner is cut in two by the start line.
    shift = int(straight[0])
    order = (np.arange(n) + shift) % n
    runs: list[list[int]] = []  # [start, end, sign] in walking order
    for i, j in enumerate(order):
        sign = int(bend[j])
        if sign == 0:
            continue
        if runs and runs[-1][2] == sign and (i - runs[-1][1]) * step <= CORNER_MERGE_GAP_M:
            runs[-1][1] = i
        else:
            runs.append([i, i, sign])
    found: list[tuple[float, float, float, int, float, float]] = []
    for start, end, sign in _split_double_apexes(runs, np.abs(curvature[order]), step):
        where = order[start : end + 1]
        k = curvature[where]
        turned = float(np.degrees(np.sum(k) * step))
        if abs(turned) < CORNER_MIN_TURN_DEG:
            continue
        # The tightest stretch, weighted, rather than the single tightest sample.
        weight = np.abs(k) ** 4
        apex = start + float(np.sum(np.arange(len(k)) * weight) / np.sum(weight))
        found.append(
            (
                ((start + shift) % n) * step,
                ((apex + shift) % n) * step,
                ((end + shift) % n) * step,
                sign,
                abs(turned),
                1 / float(np.max(np.abs(k))),
            )
        )
    found.sort(key=lambda c: c[1])
    return tuple(
        Corner(
            number=i + 1,
            start_m=start,
            apex_m=apex,
            end_m=end,
            direction="left" if sign > 0 else "right",
            turn_deg=turned,
            radius_m=radius,
        )
        for i, (start, apex, end, sign, turned, radius) in enumerate(found)
    )


def _bridge_stale(error: F, x: F, y: F, step: float) -> F:
    """The feed sometimes repeats a car's last position for a second or two, then jumps. Those
    samples say nothing about where the car was, so bridge them from the good ones either side."""
    moved = np.concatenate(([step], np.hypot(np.diff(x), np.diff(y))))
    stale = moved < 0.3 * step
    stale = stale | np.roll(stale, 1) | np.roll(stale, -1)
    if not stale.any() or np.sum(~stale) < 2:
        return error
    at = np.arange(len(error))
    out: F = np.interp(at, at[~stale], error[~stale])
    return out


@dataclass(frozen=True)
class LapPath:
    """Where a car was along the circuit at each telemetry sample."""

    time_s: F
    progress_m: F  # along the reference line; strictly increasing, about 0 to length
    lateral_m: F  # measured offset, positive to the left of the line; a few metres of noise
    complete: bool  # the telemetry covers a whole lap
    correction_m: F  # progress_m minus distance from speed alone; a jump means frozen speed data
    # How far from the timing line the positions put the car at the feed's lap start. Beyond
    # LINE_TOLERANCE_M the lap's start time is wrong, so don't trust its time against another lap.
    start_offset_m: float

    @property
    def start_ok(self) -> bool:
        return abs(self.start_offset_m) <= LINE_TOLERANCE_M


def place_lap(circuit: Circuit, lap: ResampledLap) -> LapPath:
    """Speed integrated over time moves smoothly but drifts; positions are right on average but
    coarse. So take the shape from speed and correct it slowly towards the positions."""
    complete = abs(float(lap.distance_m[-1]) / circuit.driven_m - 1) <= FULL_LAP_TOLERANCE
    rolled = (
        lap.distance_m
        * circuit.length_m
        / (float(lap.distance_m[-1]) if complete else circuit.driven_m)
    )
    if not _has_position(lap):
        zero = np.zeros(len(rolled))
        return LapPath(lap.time_s, rolled, zero, complete, zero, 0.0)
    x = lap.x * circuit.metres_per_unit - circuit.origin[0]
    y = lap.y * circuit.metres_per_unit - circuit.origin[1]
    i = _follow(x, y, circuit, rolled)
    n = len(circuit.x_m)
    tx = circuit.x_m[(i + 1) % n] - circuit.x_m[i - 1]
    ty = circuit.y_m[(i + 1) % n] - circuit.y_m[i - 1]
    size = np.hypot(tx, ty)
    tx, ty = tx / size, ty / size
    dx, dy = x - circuit.x_m[i], y - circuit.y_m[i]
    seen = circuit.s_m[i] + dx * tx + dy * ty
    half = circuit.length_m / 2
    error = (seen - rolled + half) % circuit.length_m - half
    error = _bridge_stale(error, x, y, float(rolled[-1]) / len(x))
    window = max(3, len(lap.time_s) // 40)
    kernel = np.hanning(2 * window + 1)
    weight = np.convolve(np.ones(len(error)), kernel, "same")
    # A median first: one bad position must not drag the car along the track.
    limit = 4 * float(np.median(np.abs(error - np.median(error)))) + 5.0
    error = np.clip(error, np.median(error) - limit, np.median(error) + limit)
    progress = rolled + np.convolve(error, kernel, "same") / weight
    floor = np.arange(len(progress)) * 1e-6
    progress = np.maximum.accumulate(progress - floor) + floor
    begin, finish = float(progress[0]), float(progress[-1]) - circuit.length_m
    if complete and max(abs(begin), abs(finish)) <= LINE_TOLERANCE_M:
        # The lap time is the most accurate number there is: start and end exactly on the line.
        progress = progress - np.interp(rolled, [0, circuit.length_m], [begin, finish])
    lateral = np.convolve(dy * tx - dx * ty, kernel, "same") / weight
    return LapPath(lap.time_s, progress, lateral, complete, progress - rolled, begin)
