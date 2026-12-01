import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Card } from "@f1/ui";
import type { TelemetryLap } from "@f1/contract";
import { CompareCharts, CompareState, ProcessingState } from "@/components/telemetry/compare-state";
import { FIRST_TELEMETRY_SEASON, SESSION_LABELS, TelemetryUnavailable } from "@/components/telemetry/session-picker";
import { getApi, PUBLIC } from "@/lib/api";
import { parseCompare, type LapRef } from "@/lib/compare-url";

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
  const [res, colors, tr] = await Promise.all([
    getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/compare", {
      params: { path, query: { a: `${a.driver.ref}:${a.lap_number}`, b: `${b.driver.ref}:${b.lap_number}` } },
      cache: "no-store",
    }),
    teamColors(path, a, b),
    getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/track", {
      params: { path, query: { driver: a.driver.ref, lap: a.lap_number } },
      cache: "no-store",
    }),
  ]);
  const track = tr.data && "x" in tr.data ? tr.data : null; // no map rather than no comparison
  if (!res.data || !("distance_m" in res.data)) {
    return <TelemetryUnavailable title="Comparison unavailable" detail={problemDetail(res.error) ?? `HTTP ${res.response.status}`} />;
  }
  return <CompareCharts data={res.data} a={a} b={b} colors={colors} track={track} />;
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
    <header>
      <Link href={`/telemetry?season=${season}`} className="text-xs uppercase tracking-widest text-carbon-500 hover:text-white">
        ← {season} sessions
      </Link>
      <h1 className="font-[var(--font-display)] text-4xl font-bold">
        Round {round} · {SESSION_LABELS[session]}
      </h1>
    </header>
  );
  if (path.season < FIRST_TELEMETRY_SEASON) {
    return (
      <section className="space-y-6">
        {header}
        <TelemetryUnavailable title="No telemetry for this season" detail={`Telemetry is available from ${FIRST_TELEMETRY_SEASON} onwards.`} />
      </section>
    );
  }

  // No Next data cache: a 202 must not be cached, and the api caches finished sessions itself.
  const { data, error, response } = await getApi().GET("/v1/telemetry/{season}/{rnd}/{session}/laps", {
    params: { path }, cache: "no-store",
  });
  let body;
  if (response.status === 503) {
    body = <TelemetryUnavailable title="Telemetry isn't enabled yet" detail="Lap telemetry will appear here once processing is switched on." />;
  } else if (response.status === 202) {
    body = <ProcessingState />;
  } else if (response.status === 404) {
    body = <TelemetryUnavailable title="Telemetry unavailable" detail={problemDetail(error) ?? "No telemetry for this session."} />;
  } else if (!data || data.status !== "ready") {
    throw new Error(`telemetry laps ${season}/${round}/${session}: HTTP ${response.status}`);
  } else {
    const find = (r: LapRef | null) => data.laps.find((l) => l.valid && r && l.driver.ref === r.driver && l.lap_number === r.lap);
    const lapA = find(selected.a);
    const lapB = find(selected.b);
    body = (
      <>
        <Card>
          <CompareState laps={data.laps} selected={selected} />
        </Card>
        {lapA && lapB ? (
          <Card>
            <Comparison path={path} a={lapA} b={lapB} />
          </Card>
        ) : (
          <p className="text-sm text-carbon-500">Select two comparable laps to see their traces.</p>
        )}
      </>
    );
  }
  return (
    <section className="space-y-6">
      {header}
      {body}
    </section>
  );
}
