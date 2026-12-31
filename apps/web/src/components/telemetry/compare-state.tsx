"use client";

import { usePathname, useRouter } from "next/navigation";
import { startTransition, useEffect, useMemo, useOptimistic, useState } from "react";
import type { TelemetryCompare, TelemetryLap, TelemetryTrack } from "@f1/contract";
import { buildCompare, nextSelection, type Selection } from "@/lib/compare-url";
import { resample } from "@/lib/track-geometry";
import { subscribeCursor } from "@/lib/uplot-sync";
import { DeltaChart } from "./delta-chart";
import { LapTable } from "./lap-table";
import { SectorBars } from "./sector-bars";
import { TraceChart } from "./trace-chart";
import { TrackMap } from "./track-map";

const CHANNELS = ["speed_kph", "throttle_pct", "brake", "gear", "rpm"] as const;
const code = (l: TelemetryLap) => l.driver.code ?? l.driver.family_name.toUpperCase();

/** All charts for one comparison share one cursor (syncKey), so hovering any of them moves all. */
export function CompareCharts({
  data, a, b, colors, track,
}: { data: TelemetryCompare; a: TelemetryLap; b: TelemetryLap; colors: [string, string]; track: TelemetryTrack | null }) {
  const syncKey = `${a.driver.ref}:${a.lap_number}|${b.driver.ref}:${b.lap_number}`;
  const labels = useMemo((): [string, string] => [`${code(a)} L${a.lap_number}`, `${code(b)} L${b.lap_number}`], [a, b]);
  return (
    <div className="space-y-6">
      {data.truncated || data.quality === "degraded" ? (
        <p role="note" className="text-sm text-timing-yellow">
          {data.truncated ? "The laps differ in length, so the comparison is scaled to the shorter one. " : ""}
          {data.quality === "degraded" ? "Some telemetry samples were missing and have been filled in." : ""}
        </p>
      ) : null}
      <SectorBars a={a} b={b} />
      <DeltaChart delta={data.delta_s} distance={data.distance_m} syncKey={syncKey} colors={colors} labels={labels} />
      {track ? <CompareTrack track={track} data={data} syncKey={syncKey} /> : null}
      {CHANNELS.map((c) => (
        <TraceChart key={c} channel={c} data={data} syncKey={syncKey} colors={colors} labels={labels} />
      ))}
    </div>
  );
}

/** Lap picker: the selection lives in the URL (`?a=…&b=…`), so the server renders the comparison. */
export function CompareState({ laps, selected, openable = null }: { laps: TelemetryLap[]; selected: Selection; openable?: string[] | null }) {
  const router = useRouter();
  const pathname = usePathname();
  // Ahead of the address while the page loads, so that a second lap picked meanwhile adds to the first.
  const [pick, setPick] = useOptimistic(selected);
  const drivers = [...new Map(laps.map((l) => [l.driver.ref, l.driver])).values()];
  const canOpen = (ref: string) => !openable || openable.some((l) => l.startsWith(`${ref}:`));
  const [driver, setDriver] = useState(selected.a?.driver ?? drivers.find((d) => canOpen(d.ref))?.ref ?? drivers[0]?.ref ?? "");
  const saved = openable ? drivers.filter((d) => canOpen(d.ref)).map((d) => d.family_name) : null;
  return (
    <div className="space-y-3">
      <label className="flex flex-wrap items-center gap-3 text-[15px] text-carbon-200">
        Driver
        <select
          value={driver}
          onChange={(e) => setDriver(e.target.value)}
          className="min-h-11 rounded-lg border border-carbon-700 bg-carbon-950 px-3 text-carbon-50 accent-brand hover:border-carbon-500"
        >
          {drivers.map((d) => (
            <option key={d.ref} value={d.ref}>{d.given_name} {d.family_name}</option>
          ))}
        </select>
      </label>
      <p className="text-[15px] text-carbon-500">Pick two laps: the first becomes A, the second B. Click a chosen lap again to clear it.</p>
      {saved ? <p className="text-[15px] text-timing-yellow">Lap times are saved for everyone, but traces only for the quickest lap of {new Intl.ListFormat("en-GB").format(saved)}.</p> : null}
      <div className="max-h-[28rem] overflow-y-auto">
        <LapTable
          laps={laps.filter((l) => l.driver.ref === driver)}
          selected={pick}
          openable={openable}
          onSelect={(ref) => {
            const next = nextSelection(pick, ref);
            const q = buildCompare(next.a, next.b);
            startTransition(() => {
              setPick(next);
              router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
            });
          }}
        />
      </div>
    </div>
  );
}

/** Shown while the worker processes the session (api 202); re-checks every 10 s. */
export function ProcessingState() {
  const router = useRouter();
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const tick = setInterval(() => setElapsed((s) => s + 1), 1000);
    const poll = setInterval(() => router.refresh(), 10_000);
    return () => { clearInterval(tick); clearInterval(poll); };
  }, [router]);
  return (
    <div role="status" className="rounded-[14px] bg-carbon-800 p-6">
      <p className="condensed text-[22px] font-bold">Processing telemetry…</p>
      <p className="mt-1 text-carbon-200">
        This session&apos;s laps are being prepared. This page checks again every 10 seconds
        (waiting <span className="tabular">{elapsed}</span> s).
      </p>
    </div>
  );
}

/** Lap A's racing line coloured by its speed, with a marker following the charts' cursor. */
function CompareTrack({ track, data, syncKey }: { track: TelemetryTrack; data: TelemetryCompare; syncKey: string }) {
  const [cursor, setCursor] = useState<number | null>(null);
  useEffect(() => subscribeCursor(syncKey, setCursor), [syncKey]);
  // The track comes on lap A's own grid; stretch it onto the compare grid so one index means one place.
  const n = data.distance_m.length;
  const x = useMemo(() => resample(track.x, n), [track.x, n]);
  const y = useMemo(() => resample(track.y, n), [track.y, n]);
  return (
    <figure aria-label="Track map" className="space-y-2">
      <figcaption className="condensed text-xl font-bold">Track (lap A speed)</figcaption>
      <TrackMap x={x} y={y} colorBy="speed" values={data.a.speed_kph} cursorIndex={cursor} />
    </figure>
  );
}
