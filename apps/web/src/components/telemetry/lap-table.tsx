import type { TelemetryLap } from "@f1/contract";
import { cn, compoundClass, DataTable, sectorClass } from "@f1/ui";
import { formatRef, sameLap, type LapRef, type Selection } from "@/lib/compare-url";
import { formatLapTime } from "@/lib/format";

/** Why a lap can't be compared; null when it can. */
export function invalidReason(l: TelemetryLap): string | null {
  if (l.valid) return null;
  if (l.pit_in) return "In lap";
  if (l.pit_out) return "Out lap";
  if (l.lap_time_ms === null) return "No lap time";
  return "No telemetry (lap deleted or not processed)";
}

function bestLaps(laps: TelemetryLap[]): Map<string, number> {
  const best = new Map<string, TelemetryLap>();
  for (const l of laps) {
    if (!l.valid || l.lap_time_ms === null) continue;
    const cur = best.get(l.driver.ref);
    if (!cur || l.lap_time_ms < cur.lap_time_ms!) best.set(l.driver.ref, l);
  }
  return new Map([...best].map(([ref, l]) => [ref, l.lap_number]));
}

export function LapTable({
  laps, selected, onSelect, openable = null,
}: { laps: TelemetryLap[]; selected: Selection; onSelect: (ref: LapRef) => void; openable?: string[] | null }) {
  if (laps.length === 0) return <p className="py-4 text-carbon-500">No laps recorded for this session.</p>;
  const best = bestLaps(laps);
  return (
    <DataTable role="grid" aria-label="Laps">
      <thead>
        <tr>
          <th scope="col">Driver</th>
          <th scope="col">Lap</th>
          <th scope="col">Time</th>
          <th scope="col">Sectors</th>
          <th scope="col">Tyre</th>
          <th scope="col"><span className="sr-only">Selection</span></th>
        </tr>
      </thead>
      <tbody>
        {laps.map((l) => {
          const ref = { driver: l.driver.ref, lap: l.lap_number };
          const reason = invalidReason(l) ?? (openable && !openable.includes(formatRef(ref)) ? "Telemetry of this lap isn't saved" : null);
          const side = sameLap(selected.a, ref) ? "A" : sameLap(selected.b, ref) ? "B" : null;
          const code = l.driver.code ?? l.driver.family_name.toUpperCase();
          const choose = () => { if (!reason) onSelect(ref); };
          return (
            <tr
              key={`${l.driver.ref}:${l.lap_number}`}
              aria-label={`${code} Lap ${l.lap_number}`}
              aria-selected={side !== null}
              aria-disabled={reason ? true : undefined}
              title={reason ?? undefined}
              tabIndex={reason ? -1 : 0}
              onClick={choose}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(); }
              }}
              className={cn(
                "border-t border-carbon-800",
                reason ? "cursor-not-allowed text-carbon-500" : "cursor-pointer hover:bg-carbon-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-team",
                side && "bg-carbon-800",
              )}
            >
              <td className="font-bold">{code}</td>
              <td className="tabular">{l.lap_number}</td>
              <td className="tabular">
                {formatLapTime(l.lap_time_ms)}
                {best.get(l.driver.ref) === l.lap_number ? (
                  <span className="ml-2 rounded bg-timing-purple px-1.5 text-xs font-bold text-white">Best</span>
                ) : null}
              </td>
              <td>
                <span className="flex gap-1">
                  {l.sector_colors.map((c, i) => (
                    <span key={i} role="img" aria-label={`Sector ${i + 1} ${c}`} className={cn("h-2 w-5 rounded", sectorClass[c])} />
                  ))}
                </span>
              </td>
              <td>
                {l.compound ? (
                  <span
                    role="img"
                    aria-label={`${l.compound} tyre`}
                    title={l.compound}
                    className={cn("inline-block h-2.5 w-2.5 rounded-full", compoundClass[l.compound] ?? "bg-carbon-500")}
                  />
                ) : null}
              </td>
              <td className="font-bold">{side}</td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
