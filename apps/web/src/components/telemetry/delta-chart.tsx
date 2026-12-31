"use client";

import { useMemo } from "react";
import { ChartFigure, type ChartSeries, type Playhead } from "./trace-chart";

const seconds = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(3)}`;
// Team colours are #rrggbb; append alpha for the fill.
const translucent = (hex: string) => (/^#[0-9a-f]{6}$/i.test(hex) ? `${hex}55` : hex);

/**
 * `delta` = time_b - time_a per distance sample, so above zero A is ahead (area in A's colour)
 * and below zero B is ahead (area in B's colour).
 */
export function DeltaChart({
  delta, distance, syncKey, colors, labels, playhead,
}: { delta: number[]; distance: number[]; syncKey: string; colors: [string, string]; labels: [string, string]; playhead?: Playhead | undefined }) {
  const series = useMemo((): ChartSeries[] => [
    { label: `${labels[0]} ahead`, values: delta.map((d) => Math.max(d, 0)), color: colors[0], fill: translucent(colors[0]) },
    { label: `${labels[1]} ahead`, values: delta.map((d) => Math.min(d, 0)), color: colors[1], fill: translucent(colors[1]) },
  ], [delta, colors, labels]);
  const end = delta.at(-1) ?? 0;
  const summary = end === 0 ? "Level" : `${end > 0 ? labels[0] : labels[1]} ahead by ${Math.abs(end).toFixed(3)} s`;
  return (
    <ChartFigure
      title="Delta (s)"
      caption={delta.length > 0 ? <span className="tabular text-sm" data-testid="delta-summary">{summary}</span> : null}
      x={distance}
      series={series}
      syncKey={syncKey}
      format={seconds}
      height={140}
      playhead={playhead}
    />
  );
}
