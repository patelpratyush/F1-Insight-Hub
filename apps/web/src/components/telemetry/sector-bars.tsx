import type { TelemetryLap } from "@f1/contract";
import { cn, sectorClass } from "@f1/ui";
import { formatLapTime } from "@/lib/format";

/** Three bars per lap, sized by sector time and coloured purple/green/yellow like live timing. */
export function SectorBars({ a, b }: { a: TelemetryLap; b: TelemetryLap }) {
  return (
    <figure aria-label="Sector times" className="space-y-2">
      <figcaption className="text-sm uppercase tracking-widest text-carbon-500">Sectors</figcaption>
      <ul className="space-y-2">
        {[a, b].map((lap, n) => {
          const code = lap.driver.code ?? lap.driver.family_name.toUpperCase();
          return (
            <li key={n} aria-label={`${code} sectors`} className="grid grid-cols-[3.5rem_1fr] items-center gap-2">
              <span className="font-bold">{code}</span>
              <span className="flex gap-1">
                {lap.sectors_ms.map((ms, i) => {
                  const color = lap.sector_colors[i] ?? "none";
                  const time = ms === null ? "—" : formatLapTime(ms);
                  return (
                    <span
                      key={i}
                      role="img"
                      aria-label={`Sector ${i + 1} ${time} ${color}`}
                      style={{ flexGrow: ms ?? 1 }}
                      className={cn(
                        "basis-0 rounded px-2 py-1 text-xs font-bold tabular",
                        sectorClass[color],
                        color === "green" || color === "yellow" ? "text-carbon-950" : "text-white",
                      )}
                    >
                      {time}
                    </span>
                  );
                })}
              </span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
