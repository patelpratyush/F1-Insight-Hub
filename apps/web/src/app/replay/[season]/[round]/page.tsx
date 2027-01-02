import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import { SavedNotice } from "@/components/saved-notice";
import { ReplayView } from "@/components/telemetry/replay-player";
import { SESSION_LABELS } from "@/components/telemetry/session-picker";
import { getApi, PUBLIC } from "@/lib/api";
import { parseCompare } from "@/lib/compare-url";
import { gridDriver, type GridDriver } from "@/lib/grid";
import { teamColors } from "@/lib/team-colors";

export const metadata: Metadata = {
  title: "Lap replay",
  description: "Watch real Formula 1 laps again in 3D or on a map, one car or two, with the telemetry that goes with them.",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** Names, numbers and colours for the cars. The replay works without them, so a failed read only costs the colours. */
async function grid(season: number, round: number): Promise<{ race: string | null; drivers: GridDriver[] }> {
  const { data } = await getApi().GET("/v1/races/{season}/{round}", { params: { path: { season, round } }, ...PUBLIC }).catch(() => ({ data: undefined }));
  const rows = [...new Map(Object.values(data?.results ?? {}).flat().map((r) => [r.driver.ref, r])).values()];
  const colors = await teamColors(rows.map((r) => r.team.ref));
  return { race: data?.name ?? null, drivers: rows.map((r) => gridDriver(r, colors, season)) };
}

export default async function ReplayPage({ params, searchParams }: { params: Promise<{ season: string; round: string }>; searchParams: SearchParams }) {
  const { season, round } = await params;
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round)) notFound();
  const q = await searchParams;
  const session = typeof q.session === "string" && q.session in SESSION_LABELS ? q.session : "R";
  const { a, b } = parseCompare(new URLSearchParams(Object.entries(q).flatMap(([k, v]) => (typeof v === "string" ? [[k, v]] : []))));
  const { race, drivers } = await grid(Number(season), Number(round));
  // Same source and default as the CSP connect-src in proxy.ts (see live/[sessionKey]/page.tsx).
  const api = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return (
    <section className="space-y-5">
      <SavedNotice />
      <header className="space-y-1">
        <Link href={`/replay?season=${season}`} className="inline-flex min-h-11 items-center text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50">
          All {season} sessions
        </Link>
        <h1 className="display text-4xl md:text-5xl">Lap replay</h1>
        <p className="text-lg text-carbon-200">{race ? `${season} ${race}` : `${season} season, round ${round}`}, {SESSION_LABELS[session]?.toLowerCase()}</p>
      </header>
      <ReplayView apiBaseUrl={api} season={Number(season)} round={Number(round)} session={session} a={a} b={b} drivers={drivers} />
    </section>
  );
}
