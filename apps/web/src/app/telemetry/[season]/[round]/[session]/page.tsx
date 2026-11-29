import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Card } from "@f1/ui";
import { CompareState, ProcessingState } from "@/components/telemetry/compare-state";
import { FIRST_TELEMETRY_SEASON, SESSION_LABELS, TelemetryUnavailable } from "@/components/telemetry/session-picker";
import { getApi } from "@/lib/api";
import { parseCompare } from "@/lib/compare-url";

type Params = Promise<{ season: string; round: string; session: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

const problemDetail = (e: unknown) => (e as { detail?: string } | undefined)?.detail;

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
    body = (
      <Card>
        <CompareState laps={data.laps} selected={selected} />
      </Card>
    );
  }
  return (
    <section className="space-y-6">
      {header}
      {body}
    </section>
  );
}
