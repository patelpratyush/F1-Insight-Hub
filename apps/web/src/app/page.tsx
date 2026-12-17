import { Suspense } from "react";
import { AccountDeletedNotice } from "@/components/account-deleted-notice";
import { ChampionHero, ConstructorBars, LatestNews, OffSeason, TimingTower } from "@/components/home/home-sections";
import { NextRaceCard } from "@/components/next-race-card";
import { getApi, PUBLIC } from "@/lib/api";
import { seasonStats, towerRows } from "@/lib/home";
import { isAhead, pickNextRace } from "@/lib/next-race";
import { teamColors } from "@/lib/team-colors";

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

  return (
    <div className="flex flex-col gap-8 md:gap-10">
      <Suspense><AccountDeletedNotice /></Suspense>
      {leader ? (
        <section className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,480px),1fr))] gap-6 md:gap-8">
          <ChampionHero
            leader={leader}
            gap={leader.points - (second?.points ?? leader.points)}
            rival={second ? second.driver.family_name : null}
            complete={complete}
            color={colors[leader.team.ref] ?? "#8B909C"}
          />
          <TimingTower rows={towerRows(standings, colors, 10)} title={complete ? "Final drivers' standings" : "Drivers' standings"} total={standings.length} />
        </section>
      ) : (
        <h1 className="display text-6xl md:text-8xl">Insight Hub</h1>
      )}
      <section aria-label="Around the season" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,340px),1fr))] gap-6 md:gap-8">
        {constructors.length ? <ConstructorBars rows={constructors} colors={colors} /> : null}
        {complete && leader ? (
          <OffSeason stats={seasonStats(races, standings, now)} season={leader.season} />
        ) : (
          <NextRaceCard race={next} now={now} />
        )}
        <LatestNews items={news.data?.items ?? []} now={now} />
      </section>
    </div>
  );
}
