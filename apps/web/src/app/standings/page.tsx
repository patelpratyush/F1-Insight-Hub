import type { Metadata } from "next";
import { SavedNotice } from "@/components/saved-notice";
import { FreshnessLabel } from "@/components/freshness-label";
import { ConstructorBars, ServiceDown } from "@/components/home/home-sections";
import { SeasonNote } from "@/components/season-note";
import { StandingsTable } from "@/components/standings-table";
import { getApi, PUBLIC } from "@/lib/api";
import { teamColors } from "@/lib/team-colors";

export const metadata: Metadata = { title: "Standings" };

export default async function StandingsPage({
  searchParams,
}: {
  searchParams: Promise<{ season?: string }>;
}) {
  const { season } = await searchParams;
  const requested = season && /^\d{4}$/.test(season) ? Number(season) : null;
  const query = requested !== null ? { season: requested } : {};
  const api = getApi();
  const [standings, constructors, fresh] = await Promise.all([
    api.GET("/v1/standings/drivers", { params: { query }, ...PUBLIC }).catch(() => ({ data: undefined })),
    api.GET("/v1/standings/constructors", { params: { query }, ...PUBLIC }).catch(() => ({ data: undefined })),
    api.GET("/v1/meta/freshness", PUBLIC).catch(() => ({ data: undefined })),
  ]);
  const rows = standings.data ?? [];
  const teams = constructors.data ?? [];
  const colors = await teamColors([...rows, ...teams].map((r) => r.team.ref));
  const last = fresh.data?.find((f) => f.job === "standings")?.last_success_at ?? null;
  const shown = rows[0]?.season ?? null;
  return (
    <section className="flex flex-col gap-6 md:gap-8">
      <SavedNotice />
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          {shown !== null ? <p className="text-lg text-carbon-200">{shown} championship</p> : null}
          <h1 className="display text-5xl md:text-7xl">Driver standings</h1>
        </div>
        <FreshnessLabel lastSuccessAt={last} />
      </header>
      <SeasonNote shownSeason={shown} requestedSeason={requested} currentYear={new Date().getUTCFullYear()} />
      <div className="grid items-start gap-6 md:gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        {standings.data ? <StandingsTable rows={rows} colors={colors} /> : <ServiceDown />}
        {teams.length > 0 ? <ConstructorBars rows={teams} colors={colors} /> : null}
      </div>
    </section>
  );
}
