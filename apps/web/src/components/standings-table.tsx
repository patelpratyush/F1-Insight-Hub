import Link from "@/components/link";
import type { DriverStanding } from "@f1/contract";
import { gapToLeader, NEUTRAL } from "@/lib/home";
import { h2, panel } from "./home/home-sections";

/** Full drivers' championship as a timing tower: team stripe, big driver code, points, wins, gap. */
export function StandingsTable({ rows, colors = {} }: { rows: DriverStanding[]; colors?: Record<string, string> }) {
  if (rows.length === 0) return <p className="text-carbon-500">No standings available yet.</p>;
  const lead = rows[0]?.points ?? 0;
  return (
    <div className={`${panel} pb-3 pt-6`}>
      <h2 className={`${h2} px-4 pb-3 md:px-6`}>Drivers</h2>
      <table aria-label="Driver standings" className="w-full table-fixed">
        <thead className="text-left text-sm text-carbon-500">
          <tr>
            <th scope="col" className="w-11 pb-2 pr-2 text-right font-normal md:w-14">
              <span className="sr-only">Position</span>
            </th>
            <th scope="col" className="pb-2 pl-3 font-normal">Driver</th>
            <th scope="col" className="hidden w-16 pb-2 text-right font-normal sm:table-cell">Wins</th>
            <th scope="col" className="w-14 pb-2 text-right font-normal sm:w-20">Points</th>
            <th scope="col" className="w-[4.75rem] pb-2 pr-4 text-right font-normal sm:w-20 md:w-24 md:pr-6">Gap</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const code = (r.driver.code ?? r.driver.family_name.slice(0, 3)).toUpperCase();
            const color = colors[r.team.ref] ?? NEUTRAL;
            return (
              <tr key={r.driver.id} className="border-t border-carbon-950/60 hover:bg-carbon-950/50">
                <td className="condensed pr-2 text-right text-[22px] font-bold text-carbon-500">{r.position}</td>
                <td className="p-0">
                  <Link href={`/drivers/${r.driver.ref}`} className="flex min-h-14 items-center gap-2 py-1.5 sm:gap-3 pl-3">
                    <span aria-hidden="true" className="h-9 w-1.5 shrink-0 rounded-sm" style={{ background: color }} />
                    <span className="condensed w-12 shrink-0 text-[26px] sm:w-14 sm:text-[28px] font-extrabold leading-none tracking-wide">{code}</span>
                    <span className="min-w-0 leading-tight max-[359px]:sr-only">
                      <span className="block truncate text-[15px] font-semibold"><span className="sr-only sm:not-sr-only">{r.driver.given_name}</span> {r.driver.family_name}</span>
                      <span className="block truncate text-sm text-carbon-500">{r.team.name}</span>
                    </span>
                  </Link>
                </td>
                <td className="condensed hidden text-right text-[22px] text-carbon-200 sm:table-cell">{r.wins}</td>
                <td className="condensed text-right text-[22px] font-bold">{r.points}</td>
                <td className={`condensed pr-4 text-right text-[22px] md:pr-6 ${r.points >= lead ? "text-carbon-50" : "text-carbon-200"}`}>
                  {gapToLeader(r.points, lead)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
