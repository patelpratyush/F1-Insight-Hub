import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ReplayView, type LapRef } from "@/components/telemetry/replay-player";

export const metadata: Metadata = { title: "Lap replay" };

const SESSIONS = ["R", "Q", "SPRINT", "SQ"];
const LAP_REF = /^([a-z0-9_]{2,40}):([1-9][0-9]{0,2})$/; // same rule as the API

function lapRef(raw: string | string[] | undefined): LapRef | null {
  const m = typeof raw === "string" ? LAP_REF.exec(raw) : null;
  return m ? { driver: m[1]!, lap: Number(m[2]) } : null;
}

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export default async function ReplayPage({ params, searchParams }: { params: Promise<{ season: string; round: string }>; searchParams: SearchParams }) {
  const { season, round } = await params;
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round)) notFound();
  const q = await searchParams;
  const session = typeof q.session === "string" && SESSIONS.includes(q.session) ? q.session : "R";
  const a = lapRef(q.a);
  const b = lapRef(q.b);
  // Same source and default as the CSP connect-src in proxy.ts (see live/[sessionKey]/page.tsx).
  const api = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return (
    <section className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-widest text-carbon-500">
          {season} · Round {round} · {session}
        </p>
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Lap replay</h1>
      </header>
      {a && b ? (
        <ReplayView apiBaseUrl={api} season={Number(season)} round={Number(round)} session={session} a={a} b={b} />
      ) : (
        <p className="text-carbon-200">
          Pick two laps to replay in the <Link href="/telemetry" className="underline">Telemetry Lab</Link>.
        </p>
      )}
    </section>
  );
}
