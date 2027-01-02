import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@f1/ui";
import { SavedNotice } from "@/components/saved-notice";
import { SessionList } from "@/components/calendar-grid";
import { FavoriteToggle } from "@/components/favorite-toggle";
import { RaceResults } from "@/components/race-results";
import { getApi, PUBLIC } from "@/lib/api";
import { raceDay } from "@/lib/format";
import { teamColors } from "@/lib/team-colors";

type Params = Promise<{ season: string; round: string }>;

const panel = "rounded-[14px] bg-carbon-800";
const h2 = "condensed text-[26px] font-bold leading-tight";

const load = cache(async (season: string, round: string) => {
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round)) notFound();
  const { data, response } = await getApi().GET("/v1/races/{season}/{round}", {
    params: { path: { season: Number(season), round: Number(round) } },
    ...PUBLIC,
  });
  if (response.status === 404 || response.status === 422) notFound();
  if (!data) throw new Error(`race ${season}/${round}: HTTP ${response.status}`);
  return data;
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { season, round } = await params;
  const race = await load(season, round);
  return { title: `${race.name} ${race.season}` };
}

export default async function RacePage({ params }: { params: Params }) {
  const { season, round } = await params;
  const race = await load(season, round);
  const tabs = [
    { key: "R", label: "Race" },
    { key: "Q", label: "Qualifying" },
    { key: "SPRINT", label: "Sprint" },
  ].filter((t) => t.key !== "SPRINT" || (race.results.SPRINT ?? []).length > 0);
  const colors = await teamColors(Object.values(race.results).flat().map((r) => r.team.ref));
  const weather = race.weather.at(-1);
  return (
    <section className="flex flex-col gap-6 md:gap-8">
      <SavedNotice />
      <header className="flex flex-col gap-2">
        <p className="text-lg text-carbon-200">
          Round <span className="condensed font-bold text-carbon-50">{race.round}</span> of the {race.season} season, {raceDay(race.race_date)}
        </p>
        <h1 className="display text-5xl md:text-7xl">{race.name}</h1>
        {race.circuit ? <p className="text-lg text-carbon-200">{race.circuit.name}, {race.circuit.locality}, {race.circuit.country}</p> : null}
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <Link href={`/pit-stops/${race.season}/${race.round}`} className="inline-flex min-h-11 items-center text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50">
            Pit stops and tyre strategy
          </Link>
          <FavoriteToggle kind="race" itemRef={`${race.season}-${race.round}`} label={`${race.name} ${race.season}`} />
        </div>
      </header>
      <div className={`${panel} px-2 pb-3 pt-5 md:px-4`}>
        <Tabs defaultValue="R">
          <TabsList className="mx-2 border-carbon-950/60">
            {tabs.map((t) => <TabsTrigger key={t.key} value={t.key} className="condensed min-h-11 text-xl font-bold">{t.label}</TabsTrigger>)}
          </TabsList>
          {tabs.map((t) => (
            <TabsContent key={t.key} value={t.key} className="overflow-x-auto">
              <RaceResults rows={race.results[t.key] ?? []} showTime={t.key === "Q"} colors={colors} />
            </TabsContent>
          ))}
        </Tabs>
      </div>
      <div className="grid gap-6 md:grid-cols-2 md:gap-8">
        <div className={`${panel} p-6`}>
          <h2 className={`${h2} mb-2`}>Sessions in your local time</h2>
          {race.sessions.length > 0 ? <SessionList sessions={race.sessions} /> : <p className="text-carbon-500">No sessions scheduled.</p>}
        </div>
        <div className={`${panel} p-6`}>
          <h2 className={`${h2} mb-3`}>Weather</h2>
          {weather ? (
            <dl className="grid grid-cols-2 gap-3">
              {([
                ["Air", weather.air_temp_c, "°C"],
                ["Track", weather.track_temp_c, "°C"],
                ["Rain chance", weather.rain_probability, "%"],
                ["Wind", weather.wind_kph, "km/h"],
              ] as const).map(([label, value, unit]) => (
                <div key={label} className="flex flex-col-reverse rounded-lg bg-carbon-950 px-4 py-3">
                  <dt className="text-sm text-carbon-200">{label}</dt>
                  <dd className="condensed text-[30px] font-bold leading-tight">
                    {value === null ? "–" : <>{value}<span className="ml-1 text-base font-normal text-carbon-200">{unit}</span></>}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-carbon-500">No weather data.</p>
          )}
        </div>
      </div>
    </section>
  );
}
