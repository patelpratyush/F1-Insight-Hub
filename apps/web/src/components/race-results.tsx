import Link from "@/components/link";
import type { ResultRow } from "@f1/contract";
import { formatLapTime, resultGap } from "@/lib/format";
import { NEUTRAL } from "@/lib/home";

/** Results for one session as a timing tower. `time_ms` is a lap time for qualifying (`showTime`), a race time otherwise. */
export function RaceResults({ rows, showTime = false, colors = {} }: { rows: ResultRow[]; showTime?: boolean; colors?: Record<string, string> }) {
  if (rows.length === 0) return <p className="py-4 text-carbon-500">Results not available yet</p>;
  const leaderMs = rows.find((r) => r.position === 1)?.time_ms ?? null;
  return (
    <table className="w-full tabular-nums">
      <thead className="text-left text-sm text-carbon-500">
        <tr>
          <th scope="col" className="w-12 py-2 pr-2 text-right font-normal">Pos</th>
          <th scope="col" className="py-2 pl-3 font-normal">Driver</th>
          <th scope="col" className="hidden py-2 font-normal md:table-cell">Team</th>
          <th scope="col" className="hidden py-2 text-right font-normal sm:table-cell">Grid</th>
          <th scope="col" className="py-2 pl-3 text-right font-normal">{showTime ? "Time" : "Gap"}</th>
          <th scope="col" className="py-2 pl-3 pr-4 text-right font-normal">Pts</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const podium = r.position !== null && r.position <= 3;
          return (
            <tr key={r.driver.id} className={`border-t border-carbon-950/60 ${podium ? "bg-carbon-700/40" : ""}`}>
              <td className={`condensed py-2 pr-2 text-right font-bold ${podium ? "text-[28px] text-carbon-50" : "text-[22px] text-carbon-500"}`}>
                {r.position ?? "DNF"}
              </td>
              <td className="py-2 pl-3">
                <span className="flex min-h-9 items-center gap-3">
                  <span aria-hidden="true" className="h-7 w-1.5 shrink-0 rounded-sm" style={{ background: colors[r.team.ref] ?? NEUTRAL }} />
                  <span aria-hidden="true" className={`condensed w-12 font-extrabold tracking-wide ${podium ? "text-2xl" : "text-xl"}`}>
                    {r.driver.code ?? r.driver.family_name.slice(0, 3).toUpperCase()}
                  </span>
                  <Link href={`/drivers/${r.driver.ref}`} className="inline-flex min-h-11 min-w-0 items-center truncate text-[15px] text-carbon-200 hover:text-carbon-50 hover:underline">
                    {r.driver.given_name} {r.driver.family_name}
                  </Link>
                </span>
              </td>
              <td className="hidden py-2 md:table-cell">
                <Link href={`/teams/${r.team.ref}`} className="inline-flex min-h-11 items-center text-[15px] text-carbon-200 hover:underline">{r.team.name}</Link>
              </td>
              <td className="condensed hidden py-2 text-right text-lg text-carbon-500 sm:table-cell">{r.grid ?? "–"}</td>
              <td className="condensed py-2 pl-3 text-right text-lg text-carbon-200">{showTime ? formatLapTime(r.time_ms) : resultGap(r, leaderMs)}</td>
              <td className={`condensed py-2 pl-3 pr-4 text-right text-xl font-bold ${podium ? "text-carbon-50" : "text-carbon-200"}`}>{r.points}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
