import type { StripPaint } from "../circuit/circuit-scene";
import type { ReplayLap } from "./lap-data";

export type PaintMode = "off" | "inputs" | "gain";

/** #rrggbb to the linear values the shader mixes in. */
function linear(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [n >> 16, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
}
const NONE = [0, 0, 0, 0] as const;
const BRAKE = [0.62, 0.02, 0.02, 0.92] as const;
const FULL = [0.02, 0.36, 0.09, 0.8] as const;
const PART = [0.6, 0.32, 0.02, 0.7] as const;
const STRETCH_M = 100;

/** Colours for the strips along the road: each lap's pedals, or who was quicker through each 100 m. */
export function stripPaint(mode: Exclude<PaintMode, "off">, [a, b]: [ReplayLap, ReplayLap | null], colors: [string, string]): StripPaint {
  if (mode === "inputs") {
    return (s, side) => {
      const lap = side === "left" ? a : (b ?? a);
      const r = lap.read(lap.timeAtProgress(s));
      return r.brake ? BRAKE : r.throttle_pct >= 95 ? FULL : r.throttle_pct > 5 ? PART : NONE;
    };
  }
  if (!b) return () => NONE;
  const paints = colors.map((c) => [...linear(c), 0.85] as const);
  const time = (lap: ReplayLap, k: number) => lap.timeAtProgress((k + 1) * STRETCH_M) - lap.timeAtProgress(k * STRETCH_M);
  return (s) => {
    const k = Math.floor(s / STRETCH_M);
    const gain = time(b, k) - time(a, k);
    return Math.abs(gain) < 0.002 ? NONE : gain > 0 ? paints[0]! : paints[1]!;
  };
}
