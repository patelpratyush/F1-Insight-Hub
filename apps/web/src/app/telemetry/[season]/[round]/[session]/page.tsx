import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import type { TelemetryLap } from "@f1/contract";
import { SavedNotice } from "@/components/saved-notice";
import { SavedBanner } from "@/components/saved-banner";
import { isOutage, isSwitchedOff, NOT_SAVED, openableLaps, SAVED_AT } from "@/lib/saved-data";
import { CompareCharts, CompareState, ProcessingState } from "@/components/telemetry/compare-state";
import { FIRST_TELEMETRY_SEASON } from "@/lib/lap-sessions";
import { LAPS_WAITING } from "@/lib/laps-waiting";
import { SESSION_LABELS, TelemetryUnavailable } from "@/components/telemetry/session-picker";
import { getApi, PUBLIC } from "@/lib/api";
import { buildCompare, parseCompare, type LapRef } from "@/lib/compare-url";

type Params = Promise<{ season: string; round: string; session: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

const problemDetail = (e: unknown) => (e as { detail?: string } | undefined)?.detail;

type Path = { season: number; rnd: number; session: string };
const FALLBACK: [string, string] = ["#f5f5f7", "#e10600"];

/**
 * Laps carry no team, so map driver -> team from the race's results, then team -> colour.
 * shortcut: a driver missing from the results gets a neutral colour; fine until the laps api returns teams.
 */
async function teamColors(path: Path, a: TelemetryLap, b: TelemetryLap): Promise<[string, string]> {
  const { data: race } = await getApi().GET("/v1/races/{season}/{round}", {
    params: { path: { season: path.season, round: path.rnd } }, ...PUBLIC,
  });
  const rows = Object.values(race?.results ?? {}).flat();
  const team = (l: TelemetryLap) => rows.find((r) => r.driver.ref === l.driver.ref)?.team.ref;
  return Promise.all(
    [team(a), team(b)].map(async (ref, i) => {
      if (!ref) return FALLBACK[i]!;
      const { data: t } = await getApi().GET("/v1/teams/{ref}", { params: { path: { ref } }, ...PUBLIC });
      return t?.color ?? FALLBACK[i]!;
    }),
  ) as Promise<[string, string]>;
}

async function Comparison({ path, a, b }: { path: Path; a: TelemetryLap; b: TelemetryLap }) {
  const unreachable = () => ({ data: undefined, error: undefined, response: new Response(null, { status: 502 }) });
  const [res, colors, tr] = await Promise.all([
    getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/compare", {
      params: { path, query: { a: `${a.driver.ref}:${a.lap_number}`, b: `${b.driver.ref}:${b.lap_number}` } },
      cache: "no-store",
    }).catch(unreachable),
    teamColors(path, a, b),
    getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/track", {
      params: { path, query: { driver: a.driver.ref, lap: a.lap_number } },
      cache: "no-store",
    }).catch(unreachable),
  ]);
  const track = tr.data && "x" in tr.data ? tr.data : null; // no map rather than no comparison
  if (!res.data || !("distance_m" in res.data)) {
    return <TelemetryUnavailable title="Comparison unavailable" detail={isOutage(res.response) ? `${NOT_SAVED} The session's quickest laps are saved: try two of those.` : (problemDetail(res.error) ?? "These laps can't be compared.")} />;
  }
  const saved = res.response.headers.get(SAVED_AT);
  return (
    <>
      {saved ? <SavedBanner at={saved} from="part" /> : null}
      <CompareCharts data={res.data} a={a} b={b} colors={colors} track={track} />
    </>
  );
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { season, round, session } = await params;
  return { title: `Telemetry: ${season} round ${round} ${SESSION_LABELS[session] ?? session}` };
}

export default async function TelemetrySessionPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { season, round, session } = await params;
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round) || !(session in SESSION_LABELS)) notFound();
  const path = { season: Number(season), rnd: Number(round), session };
  const sp = await searchParams;
  const selected = parseCompare(new URLSearchParams(Object.entries(sp).flatMap(([k, v]) => (typeof v === "string" ? [[k, v]] : []))));

  const header = (
    <header className="space-y-2">
      <Link href={`/telemetry?season=${season}`} className="inline-flex min-h-11 items-center text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50">
        All {season} sessions
      </Link>
      <h1 className="display text-5xl md:text-7xl">{SESSION_LABELS[session]}</h1>
      <p className="text-lg text-carbon-200">{season} season, round {round}</p>
    </header>
  );
  if (path.season < FIRST_TELEMETRY_SEASON) {
    return (
      <section className="space-y-8">
        {header}
        <TelemetryUnavailable title="No telemetry for this season" detail={`Telemetry is available from ${FIRST_TELEMETRY_SEASON} onwards.`} />
      </section>
    );
  }

  // No Next data cache: a 202 must not be cached, and the api caches finished sessions itself.
  const { data, error, response } = await getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/laps", {
    params: { path }, cache: "no-store",
  }).catch(() => ({ data: undefined, error: undefined, response: null }));
  let body;
  if (response === null || (isOutage(response) && !isSwitchedOff(response))) {
    body = <TelemetryUnavailable title="Telemetry can't be reached right now" detail={NOT_SAVED} />;
  } else if (isSwitchedOff(response)) {
    body = <TelemetryUnavailable title="Telemetry isn't enabled yet" detail="Lap telemetry will appear here once processing is switched on." />;
  } else if (response.status === 202) {
    body = data?.status === "waiting" ? <TelemetryUnavailable title={LAPS_WAITING[0]} detail={LAPS_WAITING[1]} /> : <ProcessingState />;
  } else if (response.status === 404) {
    body = <TelemetryUnavailable title={(error as { title?: string } | undefined)?.title ?? "Telemetry unavailable"} detail={problemDetail(error) ?? "No telemetry for this session."} />;
  } else if (!data || data.status !== "ready") {
    throw new Error(`telemetry laps ${season}/${round}/${session}: HTTP ${response.status}`);
  } else {
    const find = (r: LapRef | null) => data.laps.find((l) => l.valid && r && l.driver.ref === r.driver && l.lap_number === r.lap);
    const lapA = find(selected.a);
    const lapB = find(selected.b);
    body = (
      <>
        <div className="rounded-[14px] bg-carbon-800 p-5 md:p-6">
          <CompareState laps={data.laps} selected={selected} openable={openableLaps(response)} />
        </div>
        {lapA && lapB ? (
          <div className="rounded-[14px] bg-carbon-800 p-5 md:p-6">
            <Link
              href={`/replay/${season}/${path.rnd}?session=${session}&${buildCompare(selected.a, selected.b)}`}
              className="mb-6 inline-flex min-h-11 items-center rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950 hover:bg-white"
            >
              Watch these laps in 3D
            </Link>
            <Comparison path={path} a={lapA} b={lapB} />
          </div>
        ) : (
          <p className="text-carbon-200">Select two comparable laps to see their traces.</p>
        )}
      </>
    );
  }
  return (
    <section className="space-y-8">
      {header}
      <SavedNotice />
      {body}
    </section>
  );
}
