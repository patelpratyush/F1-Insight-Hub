import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { Card } from "@f1/ui";
import { SavedNotice } from "@/components/saved-notice";
import { PitTable } from "@/components/telemetry/pit-table";
import { StintTimeline } from "@/components/telemetry/stint-timeline";
import { getApi, PUBLIC } from "@/lib/api";

type Params = Promise<{ season: string; round: string }>;

const load = cache(async (season: string, round: string) => {
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round)) notFound();
  const { data, response } = await getApi().GET("/v1/races/{season}/{round}/strategy", {
    params: { path: { season: Number(season), round: Number(round) } },
    ...PUBLIC,
  });
  if (response.status === 404 || response.status === 422) notFound();
  if (!data) throw new Error(`strategy ${season}/${round}: HTTP ${response.status}`);
  return data;
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { season, round } = await params;
  await load(season, round);
  return { title: `Pit stops and tyres · ${season} Round ${round}` };
}

export default async function PitStopsPage({ params }: { params: Params }) {
  const { season, round } = await params;
  const strategy = await load(season, round);
  return (
    <section className="space-y-6">
      <SavedNotice />
      <header>
        <p className="text-xs uppercase tracking-widest text-carbon-500">
          <Link href={`/races/${season}/${round}`} className="hover:underline">{season} · Round {round}</Link>
        </p>
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Pit stops and tyre strategy</h1>
      </header>
      <Card>
        <h2 className="mb-3 text-sm uppercase tracking-widest text-carbon-500">Tyre stints</h2>
        <StintTimeline drivers={strategy.drivers} totalLaps={strategy.total_laps} />
      </Card>
      <Card>
        <h2 className="mb-2 text-sm uppercase tracking-widest text-carbon-500">Pit stops</h2>
        <PitTable drivers={strategy.drivers} />
      </Card>
    </section>
  );
}
