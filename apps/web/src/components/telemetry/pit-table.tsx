import type { DriverStrategy } from "@f1/contract";
import { cn, DataTable } from "@f1/ui";
import { formatStop } from "./stint-timeline";

/** Every pit stop of the race, fastest first; stops without a duration go last. */
export function PitTable({ drivers }: { drivers: DriverStrategy[] }) {
  const stops = drivers
    .flatMap((d) => d.pit_stops.map((p) => ({ ...p, driver: d.driver })))
    .sort((a, b) => (a.duration_ms ?? Infinity) - (b.duration_ms ?? Infinity) || a.lap - b.lap);
  if (stops.length === 0) return <p className="py-4 text-carbon-500">No pit stops recorded</p>;
  const fastest = stops[0]!.duration_ms;
  return (
    <DataTable>
      <thead>
        <tr>
          <th scope="col">Driver</th>
          <th scope="col">Lap</th>
          <th scope="col" className="text-right">Pit lane time</th>
        </tr>
      </thead>
      <tbody>
        {stops.map((s) => {
          const best = fastest !== null && s.duration_ms === fastest;
          return (
            <tr key={`${s.driver.id}-${s.lap}`} className={cn("border-t border-carbon-800", best && "font-semibold text-timing-purple")}>
              <td>{s.driver.given_name} {s.driver.family_name}</td>
              <td className="tabular">{s.lap}</td>
              <td className="tabular text-right">
                {formatStop(s.duration_ms)}
                {best ? <span className="ml-2 text-xs uppercase">Fastest</span> : null}
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
