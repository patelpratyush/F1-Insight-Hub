import type { Metadata } from "next";
import Link from "@/components/link";
import { SavedNotice } from "@/components/saved-notice";
import { ServiceDown } from "@/components/home/home-sections";
import type { RaceSummary } from "@f1/contract";
import { getApi, PUBLIC, savedAt } from "@/lib/api";
import { raceDay } from "@/lib/format";
import { keepLastGood } from "@/lib/last-good";
import { notStarted, upcomingRace } from "@/lib/next-race";

/** Said here too: a page built while the API is down makes no cached request to take it from, and would never refresh. */
export const revalidate = 60;

export const metadata: Metadata = { title: "Predictions" };

export default async function PredictionsPage() {
  // Prerendered at build time, when the API may be unreachable: render the empty state then (as Home does).
  const { data } = await getApi()
    .GET("/v1/calendar", { params: { query: {} }, ...PUBLIC })
    .catch(() => ({ data: undefined }));
  keepLastGood(!data || savedAt() !== null);
  const races = data ?? [];
  const now = new Date();
  const next = upcomingRace(races, now);
  // Before a season's first race there is one prediction at most, so last season's are listed as well.
  const waiting = notStarted(races, now);
  const before = waiting && races[0]
    ? ((await getApi().GET("/v1/calendar", { params: { query: { season: races[0].season - 1 } }, ...PUBLIC }).catch(() => ({ data: undefined }))).data ?? [])
    : [];
  return (
    <section className="flex flex-col gap-6">
      <SavedNotice />
      <header className="flex flex-col gap-2">
        <h1 className="display text-5xl md:text-7xl">Predictions</h1>
        <p className="text-lg text-carbon-200">Win, podium and points chances for every driver, with the uncertainty shown.</p>
        <Link href="/methodology" className="inline-flex min-h-11 items-center self-start text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50">
          How the model works
        </Link>
      </header>
      {!data ? (
        <ServiceDown />
      ) : races.length === 0 ? (
        <p className="text-carbon-500">No races scheduled yet.</p>
      ) : (
        <>
          <RaceList races={waiting && next ? [next] : races} next={next} />
          {before.length > 0 ? (
            <section aria-labelledby="last-season" className="flex flex-col gap-4">
              <h2 id="last-season" className="display text-3xl md:text-4xl">{`${before[0]?.season} races`}</h2>
              <RaceList races={before} next={null} />
            </section>
          ) : null}
        </>
      )}
    </section>
  );
}

function RaceList({ races, next }: { races: RaceSummary[]; next: RaceSummary | null }) {
  return (
    <ol className="overflow-hidden rounded-[14px] bg-carbon-800 py-1">
      {races.map((r) => {
        const isNext = r.round === next?.round;
        return (
          <li key={r.round} className={isNext ? "relative m-2 overflow-hidden rounded-[10px] bg-carbon-700/50" : "border-t border-carbon-950/60 first:border-t-0"}>
            {isNext ? <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1.5 bg-brand" /> : null}
            <Link
              href={`/predictions/${r.season}/${r.round}`}
              aria-current={isNext ? "true" : undefined}
              className={`grid grid-cols-[40px_1fr_auto] items-center gap-x-4 px-4 hover:bg-carbon-950/50 md:px-6 ${isNext ? "min-h-20 py-3" : "min-h-14 py-2"}`}
            >
              <span className={`condensed text-right font-bold leading-none ${isNext ? "text-[44px]" : "text-[28px] text-carbon-500"}`}>
                <span className="sr-only">Round </span>{r.round}
              </span>
              <span className="min-w-0">
                <span className={`block truncate font-semibold ${isNext ? "display text-3xl" : "text-[17px]"}`}>{r.name}</span>
                {r.circuit ? <span className="block truncate text-sm text-carbon-500">{r.circuit.country}</span> : null}
              </span>
              <span className="flex items-center gap-3">
                {isNext ? <span className="rounded bg-brand px-2 py-0.5 text-sm font-bold text-carbon-50">Next</span> : null}
                <span className="condensed min-w-[4.5rem] text-right text-lg text-carbon-200">{raceDay(r.race_date)}</span>
              </span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}
