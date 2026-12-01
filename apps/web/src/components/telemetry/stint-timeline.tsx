import type { DriverStrategy } from "@f1/contract";
import { cn, compoundClass } from "@f1/ui";

const pct = (laps: number, total: number) => `${(laps / total) * 100}%`;

export const formatStop = (ms: number | null) => (ms === null ? "—" : `${(Math.round(ms / 100) / 10).toFixed(1)} s`); // toFixed alone gives 21950 -> "21.9"

/** One horizontal bar per driver, split into stints coloured by compound, with pit-stop markers. */
export function StintTimeline({ drivers, totalLaps }: { drivers: DriverStrategy[]; totalLaps: number }) {
  if (drivers.length === 0 || totalLaps === 0) {
    return <p className="py-4 text-carbon-500">Strategy data not available yet</p>;
  }
  return (
    <div className="space-y-1.5">
      {drivers.map((d) => {
        const name = d.driver.code ?? d.driver.family_name;
        return (
          <div key={d.driver.id} className="flex items-center gap-3">
            <span className="w-12 shrink-0 text-xs tabular text-carbon-200" aria-hidden>{name}</span>
            <ol aria-label={`${d.driver.family_name} stints`} className="relative h-5 flex-1 rounded bg-carbon-800">
              {d.stints.map((s) => (
                <li
                  key={s.n}
                  title={`${s.compound} · laps ${s.lap_start}–${s.lap_end}`}
                  className={cn("absolute inset-y-0 border-r border-carbon-900", compoundClass[s.compound] ?? "bg-carbon-500")}
                  style={{ left: pct(s.lap_start - 1, totalLaps), width: pct(s.laps, totalLaps) }}
                >
                  <span className="sr-only">{`Stint ${s.n}: ${s.compound}, laps ${s.lap_start}–${s.lap_end} (${s.laps} laps)`}</span>
                </li>
              ))}
              {d.pit_stops.map((p) => (
                <li
                  key={`pit-${p.lap}`}
                  title={`Pit lap ${p.lap} · ${formatStop(p.duration_ms)}`}
                  className="absolute -inset-y-0.5 w-0.5 bg-carbon-950"
                  style={{ left: pct(p.lap, totalLaps) }}
                >
                  <span className="sr-only">{`Pit stop lap ${p.lap}, ${formatStop(p.duration_ms)}`}</span>
                </li>
              ))}
            </ol>
          </div>
        );
      })}
      <p className="pl-15 text-xs text-carbon-500">Lap 1 – {totalLaps}</p>
    </div>
  );
}
