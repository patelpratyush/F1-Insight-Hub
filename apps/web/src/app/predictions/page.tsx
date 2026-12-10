import type { Metadata } from "next";
import Link from "next/link";
import { getApi, PUBLIC } from "@/lib/api";
import { pickNextRace } from "@/lib/next-race";

export const metadata: Metadata = { title: "Predictions" };

export default async function PredictionsPage() {
  // Prerendered at build time, when the API may be unreachable: render the empty state then (as Home does).
  const { data } = await getApi()
    .GET("/v1/calendar", { params: { query: {} }, ...PUBLIC })
    .catch(() => ({ data: undefined }));
  const races = data ?? [];
  const next = pickNextRace(races, new Date());
  return (
    <section className="space-y-6">
      <header>
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Predictions</h1>
        <p className="text-carbon-200">Win, podium and points chances for every driver, with the uncertainty shown.</p>
        <Link href="/methodology" className="text-sm text-carbon-200 hover:underline">How the model works →</Link>
      </header>
      {races.length === 0 ? (
        <p className="text-carbon-500">Calendar unavailable. Try again shortly.</p>
      ) : (
        <ol className="divide-y divide-carbon-800 rounded-[var(--radius-card)] border border-carbon-800 bg-carbon-900">
          {races.map((r) => (
            <li key={r.round}>
              <Link href={`/predictions/${r.season}/${r.round}`} className="flex items-center gap-4 px-4 py-3 hover:bg-carbon-800">
                <span className="tabular w-8 text-right text-carbon-500">{r.round}</span>
                <span className="flex-1">{r.name}</span>
                {r.round === next?.round ? <span className="rounded bg-team px-2 py-0.5 text-xs font-bold uppercase">Next</span> : null}
                <span className="tabular text-sm text-carbon-500">{r.race_date}</span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
