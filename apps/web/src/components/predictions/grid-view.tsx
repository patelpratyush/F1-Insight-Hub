"use client";

import type { components } from "@f1/contract";
import { cn } from "@f1/ui";
import dynamic from "next/dynamic";
import { useMemo, useRef, useState } from "react";
import { LocalTime } from "@/components/local-time";
import { teamStyle } from "@/components/team-theme";
import { useFullscreen } from "@/hooks/use-fullscreen";
import type { GridDriver } from "@/lib/grid";
import { actualOrder, predictedOrder, sampleOrder, startingOrder, type Order, type Simulation } from "@/lib/prediction-order";
import { liveryFor } from "@/three/car/livery";
import type { FieldEntry, FieldView } from "@/three/field/field-scene";
import { formatPct } from "./probability-bars";

const FieldScene = dynamic(() => import("@/three/field/field-scene").then((m) => m.FieldScene), { ssr: false });

type Run = components["schemas"]["PredictionRunOut"];
type Row = components["schemas"]["DriverPredictionOut"];
type Result = components["schemas"]["ResultRow"];
type Mode = "start" | "predicted" | "actual" | "sample";

const NOTE: Record<Mode, string> = {
  start: "The grid the simulation started from.",
  predicted: "Ordered by average simulated finish. Arrows count places gained or lost against the starting grid.",
  actual: "The classified result. Cars that didn't finish stand unlit at the back.",
  sample: "One race exactly as the simulation drew it: one of thousands, not a forecast. Unlit cars retired in it.",
};
const button = (on: boolean) => cn("min-h-11 shrink-0 rounded-lg px-3.5 text-[15px] font-semibold", on ? "bg-carbon-50 text-carbon-950" : "bg-carbon-700 text-carbon-50 hover:bg-carbon-500/40");

export interface GridViewProps {
  run: Run;
  cars: GridDriver[];
  results: Result[];
  simulation: Simulation | null;
  selected: string;
  onSelect: (ref: string) => void;
}

/** The prediction as cars on a grid. The table holds the same numbers for anyone who can't or won't use it. */
export function GridView({ run, cars, results, simulation, selected, onSelect }: GridViewProps) {
  const [mode, setMode] = useState<Mode>("start");
  const [race, setRace] = useState(0);
  const [view, setView] = useState<FieldView>("front");
  const stage = useRef<HTMLDivElement>(null);
  const [full, toggleFull] = useFullscreen(stage);
  const orders = useMemo(
    () => ({
      start: startingOrder(run.drivers),
      predicted: predictedOrder(run.drivers),
      actual: actualOrder(run.drivers, results),
      sample: simulation ? sampleOrder(run.drivers, simulation, race) : null,
    }),
    [run, results, simulation, race],
  );
  const order: Order = orders[mode] ?? orders.start;
  const entries = useMemo<FieldEntry[]>(
    () =>
      cars.map((c) => {
        const place = order.get(c.ref) ?? { slot: cars.length - 1, out: true, change: null };
        return { ref: c.ref, livery: liveryFor(c.teamRef, c.color), number: c.number === null ? "" : String(c.number), code: c.code, placing: place, change: place.change };
      }),
    [cars, order],
  );
  const line = [...order].sort((a, b) => a[1].slot - b[1].slot).map(([ref]) => cars.find((c) => c.ref === ref)).filter((c) => c !== undefined);
  const at = line.findIndex((c) => c.ref === selected);
  const step = (by: number) => {
    const next = line[(at + by + line.length) % line.length];
    if (next) {
      onSelect(next.ref);
      setView("car");
    }
  };
  const row = run.drivers.find((d) => d.driver.ref === selected);
  const car = cars.find((c) => c.ref === selected);

  return (
    <div ref={stage} className="overflow-hidden rounded-[14px] bg-carbon-800 [&:fullscreen]:overflow-y-auto [&:fullscreen]:rounded-none">
      <div className="flex gap-1.5 overflow-x-auto p-3" role="group" aria-label="Order shown">
        <button type="button" className={button(mode === "start")} aria-pressed={mode === "start"} onClick={() => setMode("start")}>Starting grid</button>
        <button type="button" className={button(mode === "predicted")} aria-pressed={mode === "predicted"} onClick={() => setMode("predicted")}>Predicted finish</button>
        <button type="button" className={cn(button(mode === "actual"), "disabled:opacity-50")} aria-pressed={mode === "actual"} disabled={!orders.actual} title={orders.actual ? undefined : "Not raced yet"} onClick={() => setMode("actual")}>Actual finish</button>
        {simulation ? <button type="button" className={button(mode === "sample")} aria-pressed={mode === "sample"} onClick={() => setMode("sample")}>One simulated race</button> : null}
        <span className="flex-1" />
        {toggleFull ? <button type="button" className={button(false)} onClick={toggleFull}>{full ? "Exit full screen" : "Full screen"}</button> : null}
      </div>
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_330px]">
        <div className="relative">
          <FieldScene
            label={`${line.length} Formula 1 cars in ${{ start: "starting", predicted: "predicted finishing", actual: "actual finishing", sample: "simulated finishing" }[mode]} order, led by ${line.slice(0, 3).map((c) => c.name).join(", ")}`}
            className={cn("aspect-[4/5] w-full sm:aspect-[16/10]", full ? "lg:aspect-auto lg:h-[calc(100dvh-4.5rem)]" : "lg:aspect-auto lg:h-[560px]")}
            entries={entries} selected={selected} view={view}
            onSelect={(ref) => {
              onSelect(ref);
              if (view !== "whole") setView("car");
            }}
          />
          <div className="flex flex-wrap gap-1.5 p-3 lg:absolute lg:inset-x-0 lg:bottom-0" role="group" aria-label="Camera">
            <button type="button" className={button(view === "front")} aria-pressed={view === "front"} onClick={() => setView("front")}>Front rows</button>
            <button type="button" className={button(view === "whole")} aria-pressed={view === "whole"} onClick={() => setView("whole")}>Whole grid</button>
            <button type="button" className={button(view === "car")} aria-pressed={view === "car"} onClick={() => setView("car")}>Selected car</button>
            <span className="hidden flex-1 lg:block" />
            <button type="button" className={button(false)} onClick={() => step(-1)}>Car ahead</button>
            <button type="button" className={button(false)} onClick={() => step(1)}>Car behind</button>
          </div>
        </div>
        <div className="flex flex-col gap-4 p-5" aria-live="polite">
          <p className="text-[15px] leading-relaxed text-carbon-200">{NOTE[mode]}</p>
          {mode === "sample" && simulation ? (
            <div className="flex items-center gap-2">
              <button type="button" className={button(false)} disabled={race === 0} onClick={() => setRace((r) => Math.max(0, r - 1))}>Previous</button>
              <span className="tabular-nums text-carbon-200">Race {race + 1} of {simulation.samples.length}</span>
              <button type="button" className={button(false)} onClick={() => setRace((r) => (r + 1) % simulation.samples.length)}>Next</button>
            </div>
          ) : null}
          {row && car ? <DriverPanel run={run} row={row} car={car} place={order.get(selected)?.slot ?? null} out={order.get(selected)?.out ?? false} mode={mode} result={results.find((r) => r.driver.ref === selected) ?? null} /> : null}
        </div>
      </div>
    </div>
  );
}

function DriverPanel({ run, row, car, place, out, mode, result }: { run: Run; row: Row; car: GridDriver; place: number | null; out: boolean; mode: Mode; result: Result | null }) {
  const [lo, hi] = row.position_ci95;
  const facts: [string, string][] = [
    ["Win", formatPct(row.win_prob)],
    ["Podium", formatPct(row.podium_prob)],
    ["Points", formatPct(row.points_prob)],
    ["Doesn't finish", formatPct(row.dnf_prob)],
    ["Starts", `P${row.grid}`],
    ["Average finish", `P${row.expected_position.toFixed(1)}`],
    ["95% range", `P${lo} to P${hi}`],
    ["Actual finish", result ? (result.position === null ? result.status : `P${result.position}`) : "Not raced yet"],
  ];
  return (
    <section style={teamStyle(car.color)}>
      <h3 className="flex items-center gap-3">
        <span aria-hidden className="h-10 w-1.5 rounded-sm bg-team" />
        <span>
          <span className="condensed block text-[26px] font-bold leading-tight">{car.name}</span>
          <span className="block text-[15px] text-carbon-200">{car.teamName}{place === null ? "" : `, ${mode === "sample" ? "in this race " : "shown "}${out ? "out" : `P${place + 1}`}`}</span>
        </span>
      </h3>
      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5">
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt className="text-sm text-carbon-500">{k}</dt>
            <dd className="condensed text-xl font-bold tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-sm text-carbon-500">Model v{run.model_version.replace(/^v/, "")}, ran <LocalTime iso={run.created_at} /></p>
    </section>
  );
}
