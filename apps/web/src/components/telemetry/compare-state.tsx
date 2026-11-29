"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { TelemetryLap } from "@f1/contract";
import { buildCompare, nextSelection, type Selection } from "@/lib/compare-url";
import { LapTable } from "./lap-table";

/** Lap picker: the selection lives in the URL (`?a=…&b=…`), so the server renders the comparison. */
export function CompareState({ laps, selected }: { laps: TelemetryLap[]; selected: Selection }) {
  const router = useRouter();
  const pathname = usePathname();
  const drivers = [...new Map(laps.map((l) => [l.driver.ref, l.driver])).values()];
  const [driver, setDriver] = useState(selected.a?.driver ?? drivers[0]?.ref ?? "");
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-carbon-200">
        Driver
        <select
          value={driver}
          onChange={(e) => setDriver(e.target.value)}
          className="rounded border border-carbon-700 bg-carbon-900 px-2 py-1 text-white"
        >
          {drivers.map((d) => (
            <option key={d.ref} value={d.ref}>{d.given_name} {d.family_name}</option>
          ))}
        </select>
      </label>
      <p className="text-xs text-carbon-500">Pick two laps: the first becomes A, the second B. Click a chosen lap again to clear it.</p>
      <div className="max-h-[28rem] overflow-y-auto">
        <LapTable
          laps={laps.filter((l) => l.driver.ref === driver)}
          selected={selected}
          onSelect={(ref) => {
            const next = nextSelection(selected, ref);
            const q = buildCompare(next.a, next.b);
            router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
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
    <div role="status" className="rounded-[var(--radius-card)] border border-carbon-700 p-5">
      <p className="font-bold">Processing telemetry…</p>
      <p className="text-sm text-carbon-500">
        This session&apos;s laps are being prepared. This page checks again every 10 seconds
        (waiting <span className="tabular">{elapsed}</span> s).
      </p>
    </div>
  );
}
