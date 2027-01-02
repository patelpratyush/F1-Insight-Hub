import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import type { TeamProfile } from "@f1/contract";
import { SavedNotice } from "@/components/saved-notice";
import { FavoriteToggle } from "@/components/favorite-toggle";
import { h2, panel, Stat } from "@/components/home/home-sections";
import { TeamTheme } from "@/components/team-theme";
import { getApi, PUBLIC } from "@/lib/api";

type Params = Promise<{ ref: string }>;

const load = cache(async (ref: string) => {
  const { data, response } = await getApi().GET("/v1/teams/{ref}", { params: { path: { ref } }, ...PUBLIC });
  if (response.status === 404) notFound();
  if (!data) throw new Error(`team ${ref}: HTTP ${response.status}`);
  return data;
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  return { title: (await load((await params).ref)).name };
}

const th = "pb-2 text-left text-sm font-normal text-carbon-500";
const td = "condensed py-2.5 text-xl";

export default async function TeamPage({ params }: { params: Params }) {
  const team = await load((await params).ref);
  const latest = team.standings_history.reduce<TeamProfile["standings_history"][number] | null>(
    (a, s) => (a && a.season >= s.season ? a : s), null);
  return (
    <TeamTheme color={team.color}>
      <section className="flex flex-col gap-6 md:gap-8">
        <SavedNotice />
        <header data-testid="team-header" className={`${panel} relative flex min-h-[300px] flex-col justify-end overflow-hidden p-6 pl-8 md:min-h-[380px] md:p-10 md:pl-12`}>
          <span aria-hidden="true" className="absolute inset-y-0 left-0 w-2 bg-team" />
          <span aria-hidden="true" className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-team opacity-25 blur-3xl md:h-[28rem] md:w-[28rem]" />
          {team.nationality ? <p className="relative text-lg text-carbon-200">{team.nationality}</p> : null}
          <h1 className="display relative mt-1 mb-6 text-5xl leading-[0.9] md:text-7xl">{team.name}</h1>
          {latest ? (
            <dl className="relative flex flex-wrap gap-x-10 gap-y-3">
              <Stat label={`${latest.season} position`} value={`P${latest.position}`} accent />
              <Stat label="Points" value={String(latest.points)} />
              <Stat label="Wins" value={String(latest.wins)} />
            </dl>
          ) : null}
        </header>
        <FavoriteToggle kind="team" itemRef={team.ref} label={team.name} />
        <div className="grid items-start gap-6 md:gap-8 lg:grid-cols-2">
          <div className={`${panel} pb-3 pt-6`}>
            <h2 className={`${h2} px-6 pb-3`}>Drivers</h2>
            {team.drivers.length > 0 ? (
              <ul>
                {team.drivers.map((d) => (
                  <li key={d.id} className="border-t border-carbon-950/60">
                    <Link href={`/drivers/${d.ref}`} className="grid min-h-14 grid-cols-[6px_48px_1fr] items-center gap-3 px-6 hover:bg-carbon-950/50">
                      <span aria-hidden="true" className="h-9 w-1.5 rounded-sm bg-team" />
                      <span className="condensed text-right text-[28px] font-extrabold text-team">{d.number ?? ""}</span>
                      <span className="min-w-0">
                        <span className="block truncate text-base font-semibold">{d.given_name} {d.family_name}</span>
                        {d.code ? <span className="condensed block text-sm tracking-wide text-carbon-500">{d.code}</span> : null}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-6 text-carbon-200">No drivers yet.</p>
            )}
          </div>
          <div className={`${panel} p-6`}>
            <h2 className={`${h2} mb-3`}>Constructor standings</h2>
            {team.standings_history.length > 0 ? (
              <table className="w-full">
                <thead>
                  <tr>
                    <th scope="col" className={th}>Year</th><th scope="col" className={`${th} text-right`}>Position</th>
                    <th scope="col" className={`${th} text-right`}>Wins</th><th scope="col" className={`${th} text-right`}>Points</th>
                  </tr>
                </thead>
                <tbody>
                  {team.standings_history.map((s) => (
                    <tr key={s.season} className="border-t border-carbon-950/60">
                      <td className={`${td} font-bold`}>{s.season}</td>
                      <td className={`${td} text-right`}>P{s.position}</td>
                      <td className={`${td} text-right text-carbon-200`}>{s.wins}</td>
                      <td className={`${td} text-right font-bold`}>{s.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-carbon-200">No standings yet.</p>
            )}
          </div>
        </div>
      </section>
    </TeamTheme>
  );
}
