"use client";

import { useId, useMemo } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { normalizeTrack, pointAt, type Point } from "@/lib/track-geometry";

export type TrackColorBy = "speed" | "delta" | "driver";
export interface TrackCar {
  index: number;
  color: string;
  label: string;
}

const SIZE = 300;
const PADDING = 16;
const NEUTRAL = "#5c5c68"; // carbon-500
export const DRIVER_COLORS: [string, string] = ["#e10600", "#00a3ff"];

/** Slow is blue, fast is red. */
function speedColor(v: number, min: number, max: number): string {
  const t = max === min ? 0.5 : (v - min) / (max - min);
  return `hsl(${Math.round(240 * (1 - t))} 90% 55%)`;
}

const sign = (v: number, [a, b]: [string, string]) => (v > 0 ? a : v < 0 ? b : NEUTRAL);

/**
 * `values` share the x/y index space: speed in km/h, or `delta_s` (time_b - time_a) for
 * "delta" (who is ahead so far) and "driver" (who gained on each segment).
 */
function segmentColors(colorBy: TrackColorBy, values: number[] | undefined, n: number, colors: [string, string]): string[] {
  if (!values || values.length < n) return Array.from({ length: n - 1 }, () => NEUTRAL);
  const head = values.slice(0, n);
  const min = Math.min(...head);
  const max = Math.max(...head);
  return Array.from({ length: n - 1 }, (_, i) => {
    if (colorBy === "speed") return speedColor(values[i]!, min, max);
    if (colorBy === "delta") return sign(values[i + 1]!, colors);
    return sign(values[i + 1]! - values[i]!, colors);
  });
}

function startLine(points: Point[]): [Point, Point] | null {
  if (points.length < 2) return null;
  const [[x0, y0], [x1, y1]] = [points[0]!, points[1]!];
  const len = Math.hypot(x1 - x0, y1 - y0) || 1;
  const [nx, ny] = [(-(y1 - y0) / len) * 9, ((x1 - x0) / len) * 9];
  return [[x0 - nx, y0 - ny], [x0 + nx, y0 + ny]];
}

export function TrackMap({
  x,
  y,
  colorBy,
  values,
  cursorIndex = null,
  cars = [],
  colors = DRIVER_COLORS,
}: {
  x: number[];
  y: number[];
  colorBy: TrackColorBy;
  values?: number[];
  cursorIndex?: number | null;
  cars?: TrackCar[];
  colors?: [string, string];
}) {
  const reduce = useReducedMotion();
  const maskId = `track-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const { points, path } = useMemo(() => normalizeTrack(x, y, SIZE, PADDING), [x, y]);
  // Hundreds of lines that don't change while the cars move: build them once per lap, not once per frame.
  const segments = useMemo(
    () => segmentColors(colorBy, values, points.length, colors).map((stroke, i) => (
      <line key={i} data-segment="" x1={points[i]![0]} y1={points[i]![1]} x2={points[i + 1]![0]} y2={points[i + 1]![1]} stroke={stroke} />
    )),
    [colorBy, values, points, colors],
  );

  if (!path) {
    return (
      <div role="status" className="rounded-[var(--radius-card)] border border-carbon-800 bg-carbon-900 px-6 py-12 text-center text-sm text-carbon-500">
        No track position data for this lap.
      </div>
    );
  }

  const line = startLine(points);
  const cursor = cursorIndex === null ? null : pointAt(points, cursorIndex);
  return (
    <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label="Track map" className="h-auto w-full max-w-[480px]">
      <style>{"@keyframes track-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"}</style>
      <mask id={maskId}>
        {/* pathLength=1 lets the dash animation run without measuring the path. */}
        <path
          data-testid="track-reveal"
          d={path}
          fill="none"
          stroke="white"
          strokeWidth={10}
          pathLength={1}
          strokeDasharray={1}
          style={reduce ? undefined : { animation: "track-draw 1.2s ease-out both" }}
        />
      </mask>
      <path d={path} fill="none" stroke="#26262d" strokeWidth={8} strokeLinejoin="round" />
      <g mask={`url(#${maskId})`} strokeWidth={4} strokeLinecap="round">
        {segments}
      </g>
      {line ? (
        <line data-testid="start-finish" x1={line[0][0]} y1={line[0][1]} x2={line[1][0]} y2={line[1][1]} stroke="#f5f5f7" strokeWidth={3}>
          <title>Start / finish</title>
        </line>
      ) : null}
      {cars.map((car, i) => {
        const p = pointAt(points, car.index);
        const first = i > 0 ? pointAt(points, cars[0]!.index) : null;
        // Two names on one spot can't be read, so the second goes under its car while they are close.
        const under = p && first && Math.abs(p[0] - first[0]) < 26 && Math.abs(p[1] - first[1]) < 13;
        return p ? (
          <g key={i} data-testid="track-car">
            <circle cx={p[0]} cy={p[1]} r={6} fill={car.color} stroke="#0b0b0d" strokeWidth={2} />
            <text x={p[0] + 9} y={under ? p[1] + 17 : p[1] - 9} fontSize={11} fontWeight={700} fill="#f5f5f7">
              {car.label}
            </text>
          </g>
        ) : null;
      })}
      {cursor ? <circle data-testid="track-cursor" cx={cursor[0]} cy={cursor[1]} r={6} fill="#f5f5f7" stroke="#0b0b0d" strokeWidth={2} /> : null}
    </svg>
  );
}
