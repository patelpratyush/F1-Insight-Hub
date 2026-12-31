import type { TelemetryCompare, TelemetryPath } from "@f1/contract";
import { indexAtValue, valueAt } from "@/lib/track-geometry";
import type { CircuitLine } from "../circuit/circuit-line";
import type { CarState, Compound } from "../types";
import { WHEELBASE_M } from "../car/dimensions";

type Channels = TelemetryCompare["a"];

/**
 * Slopes for a monotone cubic (Fritsch and Carlson): smooth between samples, and it never overshoots them,
 * so a car can't roll backwards or run past where the data puts it.
 */
export function monotoneSlopes(x: readonly number[], y: readonly number[]): Float64Array {
  const n = Math.min(x.length, y.length);
  const m = new Float64Array(n);
  if (n < 2) return m;
  const d = new Float64Array(n - 1);
  for (let i = 0; i < n - 1; i++) {
    const h = x[i + 1]! - x[i]!;
    d[i] = h > 0 ? (y[i + 1]! - y[i]!) / h : 0;
  }
  m[0] = d[0]!;
  m[n - 1] = d[n - 2]!;
  for (let i = 1; i < n - 1; i++) {
    const [p, q] = [d[i - 1]!, d[i]!];
    if (p * q <= 0) continue; // a turning point or a stop: flat
    const [hp, hq] = [x[i]! - x[i - 1]!, x[i + 1]! - x[i]!];
    const [wp, wq] = [2 * hq + hp, hq + 2 * hp];
    m[i] = (wp + wq) / (wp / p + wq / q);
  }
  return m;
}

export function monotoneAt(x: readonly number[], y: readonly number[], m: Float64Array, at: number): number {
  const n = m.length;
  if (n === 0) return 0;
  if (at <= x[0]!) return y[0]!;
  if (at >= x[n - 1]!) return y[n - 1]!;
  const i = Math.floor(indexAtValue(x as number[], at));
  const h = x[i + 1]! - x[i]!;
  if (h <= 0) return y[i]!;
  const u = (at - x[i]!) / h;
  const u2 = u * u;
  const u3 = u2 * u;
  return y[i]! * (2 * u3 - 3 * u2 + 1) + m[i]! * h * (u3 - 2 * u2 + u) + y[i + 1]! * (3 * u2 - 2 * u3) + m[i + 1]! * h * (u3 - u2);
}

/** What the telemetry says at one moment, interpolated between samples. `brake` and `gear` never blend. */
export interface Reading {
  index: number;
  speed_kph: number;
  throttle_pct: number;
  brake: boolean;
  gear: number;
  rpm: number;
  progress_m: number;
  lateral_m: number;
  finished: boolean;
}

const G = 9.81;

/** One lap ready to replay: telemetry by time, and position along the circuit by time. */
export class ReplayLap {
  readonly seconds: number;
  private readonly slopes: Float64Array;
  private readonly accel: Float64Array;

  constructor(
    readonly channels: Channels,
    readonly path: TelemetryPath,
    readonly compound: Compound | null,
  ) {
    this.seconds = channels.time_s.at(-1) ?? 0;
    this.slopes = monotoneSlopes(path.time_s, path.progress_m);
    this.accel = longitudinal(channels);
  }

  /** Position along the circuit in metres at `t` seconds. */
  progressAt(t: number): number {
    return monotoneAt(this.path.time_s, this.path.progress_m, this.slopes, t);
  }

  /** When the car passed a point on the circuit, in seconds; clamped to the lap. */
  timeAtProgress(progress_m: number): number {
    const i = indexAtValue(this.path.progress_m, progress_m);
    return valueAt(this.path.time_s, i);
  }

  read(t: number): Reading {
    const c = this.channels;
    const index = indexAtValue(c.time_s, t);
    const nearest = Math.min(Math.round(index), c.gear.length - 1);
    return {
      index,
      speed_kph: valueAt(c.speed_kph, index),
      throttle_pct: valueAt(c.throttle_pct, index),
      brake: c.brake[nearest] ?? false,
      gear: c.gear[nearest] ?? 0,
      rpm: valueAt(c.rpm, index),
      progress_m: this.progressAt(t),
      lateral_m: valueAt(this.path.lateral_m, indexAtValue(this.path.time_s, t)),
      finished: t >= this.seconds,
    };
  }

  /**
   * Fills a car's state for time `t`. Speed, pedals, gear and rpm are telemetry. Steering follows from the
   * curvature of the road, and the small pitch and roll from the change in speed and the curvature: those
   * three are estimates for the picture and are never shown as data.
   */
  pose(t: number, line: CircuitLine, out: CarState): Reading {
    const r = this.read(t);
    const k = line.curvatureAt(r.progress_m);
    out.rolled_m = r.progress_m;
    out.steer_rad = Math.atan(WHEELBASE_M * k);
    out.speed_kph = r.speed_kph;
    out.throttle_pct = r.throttle_pct;
    out.brake = r.brake;
    out.gear = r.gear;
    out.rpm = r.rpm;
    const ahead = valueAt(this.accel as unknown as number[], r.index) / G;
    const v = r.speed_kph / 3.6;
    const sideways = (v * v * k) / G;
    out.pitch_rad = clamp(ahead * 0.0016, 0.009);
    out.roll_rad = clamp(sideways * 0.0016, 0.009);
    return r;
  }
}

const clamp = (v: number, limit: number) => Math.max(-limit, Math.min(limit, v));

/** Change of speed in m/s2, averaged over about a second so sample noise doesn't shake the car. */
function longitudinal(c: Channels): Float64Array {
  const n = c.time_s.length;
  const out = new Float64Array(n);
  let lo = 0;
  let hi = 0;
  for (let i = 0; i < n; i++) {
    const t = c.time_s[i]!;
    while (lo < i && c.time_s[lo]! < t - 0.45) lo++;
    while (hi < n - 1 && c.time_s[hi]! < t + 0.45) hi++;
    const dt = c.time_s[hi]! - c.time_s[lo]!;
    out[i] = dt > 0 ? (c.speed_kph[hi]! - c.speed_kph[lo]!) / 3.6 / dt : 0;
  }
  return out;
}

export type SyncMode = "time" | "distance";

/**
 * Two ways to line up two laps.
 * time: both left the line together, so the space between the cars is the real gap at that moment.
 * distance: both are shown at the same place on the circuit, each at its own time there, so inputs and speed
 * can be compared corner by corner. The clock is always lap A's.
 */
export function partnerTime(mode: SyncMode, a: ReplayLap, b: ReplayLap, t: number): number {
  return mode === "time" ? t : b.timeAtProgress(a.progressAt(t));
}

/** The gap in seconds at `t` seconds on the clock: time_b - time_a, so positive means A is ahead. */
export type GapAt = (t: number) => number;

/** From where each car was measured to be. The comparison's own delta_s goes by distance driven, which drifts by a few hundredths. */
export const positionGap = (a: ReplayLap, b: ReplayLap): GapAt => (t) => {
  const lead = Math.max(a.progressAt(t), b.progressAt(t));
  return b.timeAtProgress(lead) - a.timeAtProgress(lead);
};

/** time_b - time_a where the car further along is now. Same sign as the API's delta_s. */
export function gapSeconds(compare: TelemetryCompare, t: number): number {
  const lead = Math.max(indexAtValue(compare.a.time_s, t), indexAtValue(compare.b.time_s, t));
  return valueAt(compare.b.time_s, lead) - valueAt(compare.a.time_s, lead);
}
