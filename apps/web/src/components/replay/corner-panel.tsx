"use client";

import type { TelemetryCorner } from "@f1/contract";
import { useMemo } from "react";
import { cn, DataTable } from "@f1/ui";
import { ChartFigure, type ChartSeries } from "@/components/telemetry/trace-chart";
import type { ReplayLap } from "@/three/replay/lap-data";
import { cornerName, type Entry } from "./model";

type Side = TelemetryCorner["a"];
const speed = (v: number) => `${Math.round(v)} km/h`;
const kmh = (v: number) => v.toFixed(0);

export interface CornerPanelProps {
  corners: TelemetryCorner[];
  /** The circuit's own turn numbers are known. */
  official: boolean;
  names: [Entry, Entry];
  laps: [ReplayLap, ReplayLap];
  selected: number | null;
  onSelect: (i: number | null) => void;
  /** Repeat this corner slowly in the replay. */
  onWatch: (i: number) => void;
  canWatch: boolean;
}

export function CornerPanel({ corners, official, names, laps, selected, onSelect, onWatch, canWatch }: CornerPanelProps) {
  const biggest = Math.max(0.05, ...corners.map((c) => Math.abs(c.delta_s)));
  const corner = selected === null ? null : corners[selected];
  return (
    <section aria-labelledby="corners-title" className="space-y-5 rounded-[14px] bg-carbon-800 p-5 md:p-6">
      <header className="space-y-1">
        <h2 id="corners-title" className="condensed text-[26px] font-bold">Corner by corner</h2>
        <p className="max-w-3xl text-[15px] text-carbon-200">
          Where each car gains, from the straight before a corner to the straight after it. {official
            ? "Corners are found from the shape of the lap and carry the circuit's official turn numbers."
            : "Corners are found from the shape of the lap and counted from the start line. The numbers are estimates and can differ from the circuit's own."}
        </p>
      </header>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {corners.map((c, i) => {
          const ahead = c.delta_s >= 0 ? names[0] : names[1];
          return (
            <li key={i}>
              <button
                type="button" aria-pressed={selected === i} onClick={() => onSelect(selected === i ? null : i)}
                className={cn("min-h-16 w-full rounded-lg px-3 py-2 text-left", selected === i ? "bg-carbon-50 text-carbon-950" : "bg-carbon-700 hover:bg-carbon-500/40")}
              >
                <span className="block text-[15px] font-semibold">{cornerName(c, official)}</span>
                <span className={cn("tabular-nums block text-sm", selected === i ? "text-carbon-700" : "text-carbon-200")}>
                  {c.reliable ? (Math.abs(c.delta_s) < 0.0005 ? "Level" : `${ahead.label} gains ${Math.abs(c.delta_s).toFixed(3)} s`) : "Position data missing"}
                </span>
                <span aria-hidden="true" className="mt-1.5 block h-1 overflow-hidden rounded-sm bg-carbon-950/40">
                  {c.reliable ? <span className="block h-full rounded-sm" style={{ width: `${(Math.abs(c.delta_s) / biggest) * 100}%`, background: ahead.color }} /> : null}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {corner ? <CornerDetail corner={corner} official={official} names={names} laps={laps} {...(canWatch ? { onWatch: () => onWatch(selected!) } : {})} /> : null}
    </section>
  );
}

function CornerDetail({ corner, official, names, laps, onWatch }: { corner: TelemetryCorner; official: boolean; names: [Entry, Entry]; laps: [ReplayLap, ReplayLap]; onWatch?: () => void }) {
  const before = (m: number | null) => (m === null ? "None" : m <= corner.apex_m ? `${Math.round(corner.apex_m - m)} m before the apex` : `${Math.round(m - corner.apex_m)} m after the apex`);
  const rows: [string, (s: Side) => string][] = [
    ["Fastest on the way in", (s) => speed(s.entry_kph)],
    ["Slowest point", (s) => speed(s.min_kph)],
    ["Fastest on the way out", (s) => speed(s.exit_kph)],
    ["Gear at the slowest point", (s) => String(s.gear_at_min)],
    ["Braking starts", (s) => before(s.brake_start_m)],
    ["Time on the brakes", (s) => (s.brake_s === null ? "None" : `${s.brake_s.toFixed(2)} s`)],
    ["Back on the throttle", (s) => before(s.throttle_on_m)],
    ["Full throttle", (s) => before(s.full_throttle_m)],
    ["Time through here", (s) => `${s.time_s.toFixed(3)} s`],
  ];
  const { x, traces } = useMemo(() => {
    const n = 90;
    const x = Array.from({ length: n }, (_, i) => corner.start_m + ((corner.end_m - corner.start_m) * i) / (n - 1) - corner.apex_m);
    const read = laps.map((lap) => x.map((d) => lap.read(lap.timeAtProgress(d + corner.apex_m))));
    const series = (pick: "speed_kph" | "throttle_pct"): ChartSeries[] => read.map((r, i) => ({ label: names[i as 0 | 1].label, color: names[i as 0 | 1].color, values: r.map((v) => v[pick]) }));
    return { x, traces: { speed: series("speed_kph"), throttle: series("throttle_pct") } };
  }, [corner, laps, names]);
  const resolution = Math.round(Math.max(corner.a.resolution_m, corner.b.resolution_m));
  return (
    <div className="space-y-5 border-t border-carbon-700 pt-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="condensed text-[22px] font-bold">{cornerName(corner, official)}</h3>
        {onWatch ? (
          <button type="button" onClick={onWatch} className="min-h-11 rounded-lg bg-carbon-50 px-4 text-[15px] font-semibold text-carbon-950">Watch it at quarter speed</button>
        ) : null}
      </div>
      {corner.notes.length > 0 ? <ul className="list-disc space-y-1 pl-5 text-[17px]">{corner.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <DataTable>
          <thead>
            <tr>
              <th scope="col"><span className="sr-only">Measure</span></th>
              {names.map((n) => <th key={n.label} scope="col">{n.label}</th>)}
            </tr>
          </thead>
          <tbody className="[&_td]:tabular-nums">
            {rows.map(([label, show]) => (
              <tr key={label}>
                <th scope="row" className="text-left font-normal text-carbon-200">{label}</th>
                <td>{show(corner.a)}</td>
                <td>{show(corner.b)}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        <div className="space-y-4">
          <ChartFigure title="Speed (km/h), by distance from the apex" x={x} series={traces.speed} syncKey="corner" format={kmh} height={150} />
          <ChartFigure title="Throttle (%)" x={x} series={traces.throttle} syncKey="corner" format={kmh} height={110} />
        </div>
      </div>
      <p className="max-w-3xl text-sm text-carbon-500">
        The feed samples each car about four times a second, or every {resolution} m here, so braking and throttle points are good to
        roughly that distance. The brake channel is only on or off: how hard each driver brakes isn&apos;t published.
      </p>
    </div>
  );
}
