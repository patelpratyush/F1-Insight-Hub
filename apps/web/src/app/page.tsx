import { Suspense } from "react";
import { SavedNotice } from "@/components/saved-notice";
import { AccountDeletedNotice } from "@/components/account-deleted-notice";
import { ChampionHero, ConstructorBars, Explore, LatestNews, OffSeason, ServiceDown, TimingTower } from "@/components/home/home-sections";
import { NextRaceCard } from "@/components/next-race-card";
import type { RaceSummary } from "@f1/contract";
import type { Featured } from "@/components/home/home-sections";
import { getApi, PUBLIC, savedAt } from "@/lib/api";
import { seasonStats, towerRows } from "@/lib/home";
import { keepLastGood } from "@/lib/last-good";
import { isAhead, notStarted, pickNextRace } from "@/lib/next-race";
import { teamColors } from "@/lib/team-colors";

/** Said here too: a page built while the API is down makes no cached request to take it from, and would never refresh. */
export const revalidate = 60;

/** The most recent race that has been run, preferring one whose laps can be replayed. */
async function latestRace(races: RaceSummary[], now: Date): Promise<Featured | null> {
  const run = races.filter((r) => new Date(`${r.race_date}T23:59:59Z`) <= now).sort((a, b) => b.round - a.round);
  const newest = run[0];
  if (!newest) return null;
  const { data } = await getApi().GET("/v1/telemetry/sessions", { params: { query: { season: newest.season } }, ...PUBLIC }).catch(() => ({ data: undefined }));
  const sessions = (data ?? []).filter((s) => s.telemetry_status === "ready");
  const race = run.find((r) => sessions.some((s) => s.round === r.round)) ?? newest;
  const types = sessions.filter((s) => s.round === race.round).map((s) => s.type);
  return { season: race.season, round: race.round, race: race.name, session: types.includes("Q") ? "Q" : (types[0] ?? null) };
}

export default async function Home() {
  // Prerendered at build time, when the API may be unreachable: every read falls back to empty.
  const api = getApi();
  const none = () => ({ data: undefined });
  const [calendar, drivers, teams, news] = await Promise.all([
    api.GET("/v1/calendar", { params: { query: {} }, ...PUBLIC }).catch(none),
    api.GET("/v1/standings/drivers", { params: { query: {} }, ...PUBLIC }).catch(none),
    api.GET("/v1/standings/constructors", { params: { query: {} }, ...PUBLIC }).catch(none),
    api.GET("/v1/news", { params: { query: { limit: 4 } }, ...PUBLIC }).catch(none),
  ]);
  const races = calendar.data ?? [];
  const standings = drivers.data ?? [];
  const constructors = (teams.data ?? []).slice(0, 5);
  const colors = await teamColors([...standings.slice(0, 10), ...constructors].map((r) => r.team.ref));
  const now = new Date();
  const next = pickNextRace(races, now);
  const complete = races.length > 0 && !races.some((r) => r.sessions.some((s) => s.status === "live" || isAhead(s, now)));
  const [leader, second] = standings;
  // Until the first race of a new season the table, and the last race to look back at, are the old season's.
  const waiting = leader !== undefined && races[0] !== undefined && races[0].season > leader.season && notStarted(races, now);
  const over = complete || waiting;
  const raced = waiting ? ((await api.GET("/v1/calendar", { params: { query: { season: leader.season } }, ...PUBLIC }).catch(none)).data ?? []) : races;
  const down = !calendar.data && !drivers.data && !teams.data;
  keepLastGood(down || savedAt() !== null);
  const latest = await latestRace(raced, now);

  return (
    <div className="flex flex-col gap-8 md:gap-10">
      <Suspense><AccountDeletedNotice /></Suspense>
        <SavedNotice />
      {leader ? (
        <section className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,480px),1fr))] gap-6 md:gap-8">
          <ChampionHero
            leader={leader}
            gap={leader.points - (second?.points ?? leader.points)}
            rival={second ? second.driver.family_name : null}
            complete={over}
            color={colors[leader.team.ref] ?? "#8B909C"}
          />
          <TimingTower rows={towerRows(standings, colors, 10)} title={over ? "Final drivers' standings" : "Drivers' standings"} total={standings.length} />
        </section>
      ) : (
        <h1 className="display text-6xl md:text-8xl">Insight Hub</h1>
      )}
      {down ? <ServiceDown /> : null}
      <Explore latest={latest} team={constructors[1]?.team.ref ?? leader?.team.ref ?? null} />
      {down ? null : <section aria-label="Around the season" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,340px),1fr))] gap-6 md:gap-8">
        {constructors.length ? <ConstructorBars rows={constructors} colors={colors} /> : null}
        {complete && leader ? (
          <OffSeason stats={seasonStats(races, standings, now)} season={leader.season} />
        ) : (
          <NextRaceCard race={next} now={now} />
        )}
        <LatestNews items={news.data?.items ?? []} now={now} />
      </section>}
    </div>
  );
}
