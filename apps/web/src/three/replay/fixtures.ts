import type { TelemetryCircuit, TelemetryCompare, TelemetryPath } from "@f1/contract";

/** Test data: an oval of two 400 m straights joined by 100 m radius bends, driven anticlockwise. */
export const OVAL_M = 800 + 2 * Math.PI * 100;

export function ovalAt(s: number): [number, number] {
  const turn = Math.PI * 100;
  if (s < 400) return [s, 0];
  if (s < 400 + turn) return [400 + 100 * Math.sin((s - 400) / 100), 100 - 100 * Math.cos((s - 400) / 100)];
  if (s < 800 + turn) return [400 - (s - 400 - turn), 200];
  return [-100 * Math.sin((s - 800 - turn) / 100), 100 + 100 * Math.cos((s - 800 - turn) / 100)];
}

export function oval(z: ((s: number) => number) | null = null): TelemetryCircuit {
  const n = Math.round(OVAL_M / 4);
  const at = Array.from({ length: n }, (_, i) => (i * OVAL_M) / n);
  const corner = (number: number, start_m: number) => ({ number, turns: [], start_m, apex_m: start_m + 157, end_m: start_m + 314, direction: "left" as const, turn_deg: 180, radius_m: 100 });
  return {
    length_m: OVAL_M, step_m: OVAL_M / n, x: at.map((s) => ovalAt(s)[0]), y: at.map((s) => ovalAt(s)[1]), z: z && at.map(z),
    corners: [corner(1, 400), corner(2, 800 + Math.PI * 100)], turns: [], setting: null, sectors_m: [450, 950], laps_used: 10, spread_m: 0.5,
  };
}

/** A lap at a steady speed that covers the oval in `seconds`. */
export function steadyLap(seconds: number, n = 121): { channels: TelemetryCompare["a"]; path: TelemetryPath } {
  const time_s = Array.from({ length: n }, (_, i) => (seconds * i) / (n - 1));
  const kph = (OVAL_M / seconds) * 3.6;
  return {
    channels: {
      time_s, speed_kph: time_s.map(() => kph), throttle_pct: time_s.map(() => 100), brake: time_s.map((t) => t > seconds / 2),
      gear: time_s.map((_, i) => (i < n / 2 ? 7 : 4)), rpm: time_s.map(() => 11000),
    },
    path: {
      time_s, progress_m: time_s.map((t) => (t / seconds) * OVAL_M), lateral_m: time_s.map(() => 0.5), complete: true, start_ok: true, start_offset_m: 0,
    },
  };
}
