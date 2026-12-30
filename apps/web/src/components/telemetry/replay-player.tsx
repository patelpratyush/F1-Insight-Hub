"use client";

import { ReplayStudio } from "@/components/replay/replay-studio";
import { LapPickers } from "@/components/replay/lap-pickers";
import { entries } from "@/components/replay/model";
import { useReplayData, type ReplaySource } from "@/components/replay/use-replay-data";
import { useMemo } from "react";
import type { LapRef } from "@/lib/compare-url";
import type { GridDriver } from "@/lib/grid";

const NOBODY: GridDriver[] = [];

const COPY = {
  loading: ["Loading laps", "Fetching this session's telemetry."],
  processing: ["Telemetry is processing", "This session's telemetry isn't ready yet. This page retries on its own."],
  disabled: ["Telemetry isn't enabled yet", "Lap telemetry isn't switched on for this site yet. Race results and live timing still work."],
  none: ["No laps to replay", "None of this session's laps has complete telemetry."],
  error: ["Couldn't load the replay", ""],
} as const;

/** Loads the chosen laps, or the session's two quickest when none are chosen, and plays them. */
export function ReplayView({ a, b, drivers = NOBODY, ...source }: ReplaySource & { a: LapRef | null; b: LapRef | null; drivers?: GridDriver[] }) {
  const { laps, load, retry } = useReplayData(source, a, b);
  const names = useMemo(() => (load.kind === "ready" ? entries(load.a, load.b, drivers, laps) : null), [load, drivers, laps]);

  if (load.kind === "ready" && names) {
    const key = `${load.a.driver}:${load.a.lap}|${load.b?.driver}:${load.b?.lap}`;
    return (
      <div className="space-y-6">
        {laps ? <LapPickers laps={laps} a={names[0]} b={names[1]} session={source.session} /> : null}
        <ReplayStudio key={key} data={load} names={names} />
      </div>
    );
  }
  const [title, text] = COPY[load.kind === "ready" ? "loading" : load.kind];
  return (
    <div role="status" className="rounded-[14px] bg-carbon-800 px-6 py-12 text-center">
      <p className="condensed text-2xl font-bold">{title}</p>
      <p className="mt-2 text-[15px] text-carbon-200">{load.kind === "error" ? load.message : text}</p>
      {load.kind === "error" ? (
        <button type="button" onClick={retry} className="mt-4 min-h-11 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950">Try again</button>
      ) : null}
    </div>
  );
}
