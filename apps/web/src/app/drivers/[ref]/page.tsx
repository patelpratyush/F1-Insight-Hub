import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { SavedNotice } from "@/components/saved-notice";
import { DriverHeader } from "@/components/driver-header";
import { FavoriteToggle } from "@/components/favorite-toggle";
import { h2, panel } from "@/components/home/home-sections";
import { TeamTheme } from "@/components/team-theme";
import { getApi, PUBLIC } from "@/lib/api";
import { NEUTRAL } from "@/lib/home";
import { teamColors } from "@/lib/team-colors";

type Params = Promise<{ ref: string }>;

const load = cache(async (ref: string) => {
  const { data, response } = await getApi().GET("/v1/drivers/{ref}", { params: { path: { ref } }, ...PUBLIC });
  if (response.status === 404) notFound();
  if (!data) throw new Error(`driver ${ref}: HTTP ${response.status}`);
  return data;
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const d = await load((await params).ref);
  return { title: `${d.given_name} ${d.family_name}` };
}

const th = "pb-2 text-left text-sm font-normal text-carbon-500";
const td = "condensed py-2.5 text-xl";

export default async function DriverPage({ params }: { params: Params }) {
  const driver = await load((await params).ref);
  // The profile has no colour of its own: theme by the team of the latest race.
  const team = driver.recent_results[0]?.team ?? null;
  const color = team ? (await teamColors([team.ref]))[team.ref] ?? NEUTRAL : NEUTRAL;
  return (
    <TeamTheme color={color}>
      <section className="flex flex-col gap-6 md:gap-8">
        <SavedNotice />
        <DriverHeader driver={driver} team={team} />
        <FavoriteToggle kind="driver" itemRef={driver.ref} label={`${driver.given_name} ${driver.family_name}`} />
        <div className="grid items-start gap-6 md:gap-8 lg:grid-cols-2">
          <div className={`${panel} p-6`}>
            <h2 className={`${h2} mb-4`}>Recent races</h2>
            {driver.recent_results.length > 0 ? (
              <ol className="flex flex-wrap gap-2">
                {driver.recent_results.map((r, i) => (
                  <li key={i} title={r.status} className={`condensed flex h-12 min-w-14 items-center justify-center rounded-lg px-3 text-2xl font-bold ${r.position === 1 ? "bg-carbon-950 ring-2 ring-inset ring-team" : "bg-carbon-950"}`}>
                    {r.position !== null ? `P${r.position}` : "DNF"}
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-carbon-200">No results yet.</p>
            )}
          </div>
          {driver.team_history.length > 0 ? (
            <div className={`${panel} p-6`}>
              <h2 className={`${h2} mb-3`}>Teams</h2>
              <ul>
                {driver.team_history.map((t) => (
                  <li key={`${t.season}-${t.from_round}`} className="flex items-baseline gap-4 border-t border-carbon-950/60 py-2.5">
                    <span className="condensed w-14 text-xl font-bold">{t.season}</span>
                    <span className="flex-1 font-semibold">{t.team}</span>
                    <span className="text-sm text-carbon-500">
                      {t.to_round === null ? `From round ${t.from_round}` : `Rounds ${t.from_round} to ${t.to_round}`}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
        <div className={`${panel} p-6`}>
          <h2 className={`${h2} mb-3`}>Seasons</h2>
          {driver.seasons.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    <th scope="col" className={th}>Year</th><th scope="col" className={th}>Team</th>
                    <th scope="col" className={`${th} text-right`}>Position</th><th scope="col" className={`${th} text-right`}>Wins</th>
                    <th scope="col" className={`${th} text-right`}>Points</th>
                  </tr>
                </thead>
                <tbody>
                  {driver.seasons.map((s) => (
                    <tr key={s.year} className="border-t border-carbon-950/60">
                      <td className={`${td} font-bold`}>{s.year}</td>
                      <td className="py-2.5 pr-3 text-carbon-200">{s.team}</td>
                      <td className={`${td} text-right`}>P{s.position}</td>
                      <td className={`${td} text-right text-carbon-200`}>{s.wins}</td>
                      <td className={`${td} text-right font-bold`}>{s.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-carbon-200">No standings yet.</p>
          )}
        </div>
      </section>
    </TeamTheme>
  );
}
