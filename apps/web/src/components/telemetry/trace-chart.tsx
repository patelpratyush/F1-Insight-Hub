"use client";

import "uplot/dist/uPlot.min.css";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type uPlot from "uplot";
import type { TelemetryCompare } from "@f1/contract";
import { DataTable } from "@f1/ui";
import { indexAtValue, valueAt } from "@/lib/track-geometry";
import { publishCursor, syncedCursor } from "@/lib/uplot-sync";

export interface ChartSeries {
  label: string;
  values: number[];
  color: string;
  dash?: number[];
  fill?: string;
  stepped?: boolean;
}

/** Ties a chart to a replay: a line at the current place, and dragging the chart moves the replay. Keep it stable. */
export interface Playhead {
  /** Fractional sample index right now. */
  index: () => number;
  subscribe: (fn: () => void) => () => void;
  seek: (index: number) => void;
}

const AXIS = { stroke: "#d4d4dc", grid: { stroke: "#26262d" }, ticks: { stroke: "#26262d" } };
const metres = (v: number) => `${Math.round(v)} m`;

/**
 * A uPlot canvas in a labelled figure, with a "View as table" fallback. uPlot is imported in the
 * effect, so it never runs on the server. The hovered sample index is written to
 * `data-cursor-index` directly (no React render per mouse move) and republished for the track map.
 */
export function ChartFigure({
  title, caption, x, series, syncKey, format, height = 160, playhead,
}: {
  title: string; caption?: ReactNode; x: number[]; series: ChartSeries[]; syncKey: string;
  format: (v: number) => string; height?: number; playhead?: Playhead | undefined;
}) {
  const fig = useRef<HTMLElement>(null);
  const target = useRef<HTMLDivElement>(null);
  const [table, setTable] = useState(false);

  useEffect(() => {
    const el = target.current;
    if (x.length === 0 || !el) return;
    let plot: uPlot | undefined;
    let ro: ResizeObserver | undefined;
    let unlink: (() => void) | undefined;
    let cancelled = false;
    void import("uplot").then(({ default: UPlot }) => {
      if (cancelled) return;
      const opts: uPlot.Options = {
        width: el.clientWidth || 600,
        height,
        scales: { x: { time: false } },
        axes: [{ ...AXIS, values: (_u, ticks) => ticks.map(metres) }, { ...AXIS, size: 56 }],
        series: [
          { label: "Distance", value: (_u, v) => (v == null ? "—" : metres(v)) },
          ...series.map((s): uPlot.Series => ({
            label: s.label,
            stroke: s.color,
            width: 1.5,
            points: { show: false },
            value: (_u, v) => (v == null ? "—" : format(v)),
            ...(s.dash ? { dash: s.dash } : {}),
            ...(s.fill ? { fill: s.fill, fillTo: 0 } : {}),
            ...(s.stepped ? { paths: UPlot.paths.stepped!({ align: 1 }) } : {}),
          })),
        ],
        cursor: syncedCursor(syncKey),
        legend: { live: true },
        hooks: {
          setCursor: [
            (u) => {
              const idx = u.cursor.idx ?? null;
              if (fig.current) fig.current.dataset.cursorIndex = idx === null ? "" : String(idx);
              publishCursor(syncKey, idx);
            },
          ],
        },
      };
      plot = new UPlot(opts, [x, ...series.map((s) => s.values)], el);
      const place = playhead ? linkPlayhead(plot, x, playhead) : null;
      unlink = place?.stop;
      if (typeof ResizeObserver !== "undefined") {
        ro = new ResizeObserver(() => {
          plot?.setSize({ width: el.clientWidth, height });
          place?.draw();
        });
        ro.observe(el);
      }
    });
    return () => {
      cancelled = true;
      ro?.disconnect();
      unlink?.();
      plot?.destroy();
    };
  }, [x, series, syncKey, format, height, playhead]);

  return (
    <figure ref={fig} aria-label={title} data-cursor-index="" className="space-y-2">
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="condensed text-xl font-bold">{title}</span>
        {caption}
        {x.length > 0 ? (
          <button type="button" onClick={() => setTable((t) => !t)} aria-expanded={table} className="text-xs text-carbon-200 underline hover:text-white">
            {table ? "Hide table" : "View as table"}
          </button>
        ) : null}
      </figcaption>
      {x.length === 0 ? (
        <p className="py-6 text-sm text-carbon-500">No telemetry samples for this lap, so there is nothing to plot.</p>
      ) : (
        <div ref={target} className="telemetry-chart" />
      )}
      {table ? (
        <div className="max-h-64 overflow-y-auto">
          <DataTable>
            <thead>
              <tr>
                <th scope="col">Distance</th>
                {series.map((s) => <th key={s.label} scope="col">{s.label}</th>)}
              </tr>
            </thead>
            <tbody className="tabular">
              {x.map((d, i) => (
                <tr key={i}>
                  <td>{metres(d)}</td>
                  {series.map((s) => <td key={s.label}>{format(s.values[i]!)}</td>)}
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      ) : null}
    </figure>
  );
}

function linkPlayhead(plot: uPlot, x: number[], playhead: Playhead) {
  const line = document.createElement("div");
  line.className = "pointer-events-none absolute inset-y-0 left-0 w-0.5 bg-timing-yellow";
  plot.over.append(line);
  const draw = () => {
    line.style.transform = `translateX(${plot.valToPos(valueAt(x, playhead.index()), "x") - 1}px)`;
  };
  const drag = (e: PointerEvent) => {
    if (e.type === "pointermove" && e.buttons === 0) return;
    if (e.type === "pointerdown") plot.over.setPointerCapture(e.pointerId);
    playhead.seek(indexAtValue(x, plot.posToVal(e.clientX - plot.over.getBoundingClientRect().left, "x")));
  };
  plot.over.style.touchAction = "pan-y";
  plot.over.addEventListener("pointerdown", drag);
  plot.over.addEventListener("pointermove", drag);
  const unsubscribe = playhead.subscribe(draw);
  requestAnimationFrame(draw); // uPlot sizes its scales in a microtask
  return { draw, stop: unsubscribe };
}

export type Channel = "speed_kph" | "throttle_pct" | "brake" | "gear" | "rpm";

const CHANNELS: Record<Channel, { title: string; format: (v: number) => string; stepped?: boolean }> = {
  speed_kph: { title: "Speed (km/h)", format: (v) => v.toFixed(0) },
  throttle_pct: { title: "Throttle (%)", format: (v) => v.toFixed(0) },
  brake: { title: "Brake", format: (v) => (v ? "On" : "Off"), stepped: true },
  gear: { title: "Gear", format: (v) => v.toFixed(0), stepped: true },
  rpm: { title: "RPM", format: (v) => v.toFixed(0) },
};

/** One channel for both laps; when both drivers share a team colour, lap B is dashed. */
export function TraceChart({
  channel, data, syncKey, colors, labels, playhead,
}: { channel: Channel; data: TelemetryCompare; syncKey: string; colors: [string, string]; labels: [string, string]; playhead?: Playhead | undefined }) {
  const cfg = CHANNELS[channel];
  const series = useMemo((): ChartSeries[] => {
    const values = (side: "a" | "b") => data[side][channel].map(Number); // brake: bool -> 0/1
    const sameColor = colors[0].toLowerCase() === colors[1].toLowerCase();
    return [
      { label: labels[0], values: values("a"), color: colors[0], ...(cfg.stepped ? { stepped: true } : {}) },
      { label: labels[1], values: values("b"), color: colors[1], ...(cfg.stepped ? { stepped: true } : {}), ...(sameColor ? { dash: [6, 4] } : {}) },
    ];
  }, [data, channel, colors, labels, cfg.stepped]);
  return <ChartFigure title={cfg.title} x={data.distance_m} series={series} syncKey={syncKey} format={cfg.format} playhead={playhead} />;
}
