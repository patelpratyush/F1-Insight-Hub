import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { PredictionView } from "@/components/predictions/prediction-table";

type Params = Promise<{ season: string; round: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { season, round } = await params;
  return { title: `Prediction: ${season} round ${round}` };
}

export default async function PredictionPage({ params }: { params: Params }) {
  const { season, round } = await params;
  if (!/^\d{4}$/.test(season) || !/^\d{1,2}$/.test(round)) notFound();
  // Same source and default as the CSP connect-src in proxy.ts (see replay/[season]/[round]/page.tsx).
  const api = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return (
    <section className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-widest text-carbon-500">{season} · Round {round}</p>
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Race prediction</h1>
        <Link href={`/races/${season}/${round}`} className="text-sm text-carbon-200 hover:underline">Race details →</Link>
      </header>
      <PredictionView apiBaseUrl={api} season={Number(season)} round={Number(round)} />
    </section>
  );
}
