"use client";

import type { TelemetryLap } from "@f1/contract";
import { usePathname, useRouter } from "next/navigation";
import { startTransition, useMemo, useOptimistic } from "react";
import { formatRef, sameLap, type LapRef } from "@/lib/compare-url";
import { formatLapTime } from "@/lib/format";
import type { Entry } from "./model";
import { Choice } from "./transport";

interface DriverLaps {
  ref: string;
  name: string;
  laps: TelemetryLap[];
  best: TelemetryLap;
}

/** Drivers with at least one comparable lap, quickest first. */
export function byDriver(laps: readonly TelemetryLap[]): DriverLaps[] {
  const found = new Map<string, DriverLaps>();
  for (const l of laps) {
    if (!l.valid || l.lap_time_ms === null) continue;
    const d = found.get(l.driver.ref);
    if (!d) found.set(l.driver.ref, { ref: l.driver.ref, name: `${l.driver.given_name} ${l.driver.family_name}`, laps: [l], best: l });
    else {
      d.laps.push(l);
      if (l.lap_time_ms < d.best.lap_time_ms!) d.best = l;
    }
  }
  return [...found.values()].sort((x, y) => x.best.lap_time_ms! - y.best.lap_time_ms!);
}

export interface Pair {
  a: LapRef;
  b: LapRef | null;
}

/**
 * Driver and lap for each side. The choice lives in the address, so a replay can be shared or bookmarked.
 * `chosen` can be ahead of `a` and `b`, the laps on show: the menus follow the choice at once, not when it has loaded.
 */
export function LapPickers({ laps, a, b, chosen, session }: { laps: TelemetryLap[]; a: Entry; b: Entry | null; chosen: Pair; session: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const drivers = useMemo(() => byDriver(laps), [laps]);
  const [pick, setPick] = useOptimistic(chosen);
  const go = (nextA: LapRef, nextB: LapRef | null) =>
    startTransition(() => {
      setPick({ a: nextA, b: nextB });
      router.replace(`${pathname}?session=${session}&a=${formatRef(nextA)}${nextB ? `&b=${formatRef(nextB)}` : ""}`, { scroll: false });
    });
  const loading = !sameLap(pick.a, a.ref) || (pick.b ? !sameLap(pick.b, b?.ref ?? null) : b !== null);

  const side = (ref: LapRef | null, shown: Entry | null, title: string, set: (r: LapRef | null) => void, optional: boolean) => {
    const own = drivers.find((d) => d.ref === ref?.driver);
    return (
      <fieldset className="flex min-w-0 max-w-full items-center gap-2">
        <legend className="sr-only">{title}</legend>
        <span aria-hidden="true" className="h-9 w-1.5 shrink-0 rounded-sm" style={{ background: shown && shown.ref.driver === ref?.driver ? shown.color : "transparent" }} />
        <Choice
          label={`${title} driver`} hideLabel value={ref?.driver ?? ""}
          onChange={(v) => {
            const d = drivers.find((x) => x.ref === v);
            set(d ? { driver: d.ref, lap: d.best.lap_number } : null);
          }}
        >
          {optional ? <option value="">No comparison</option> : null}
          {drivers.map((d) => <option key={d.ref} value={d.ref}>{d.name}</option>)}
        </Choice>
        {ref && own ? (
          <Choice label={`${title} lap`} hideLabel value={String(ref.lap)} onChange={(v) => set({ driver: own.ref, lap: Number(v) })}>
            {own.laps.map((l) => (
              <option key={l.lap_number} value={l.lap_number}>
                Lap {l.lap_number} · {formatLapTime(l.lap_time_ms)}{l === own.best ? " (best)" : ""}
              </option>
            ))}
          </Choice>
        ) : null}
      </fieldset>
    );
  };
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      {side(pick.a, a, "First car", (r) => r && go(r, pick.b), false)}
      {side(pick.b, b, "Second car", (r) => go(pick.a, r), true)}
      {pick.b ? (
        <button type="button" onClick={() => go(pick.b!, pick.a)} className="min-h-11 rounded-lg bg-carbon-700 px-3.5 text-[15px] font-semibold hover:bg-carbon-500/40">Swap</button>
      ) : null}
      <span role="status" className="text-[15px] text-carbon-200">{loading ? "Loading the lap" : ""}</span>
    </div>
  );
}
