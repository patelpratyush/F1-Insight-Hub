import type { Metadata } from "next";
import Link from "@/components/link";
import { notFound } from "next/navigation";
import { SavedNotice } from "@/components/saved-notice";
import { getApi, PUBLIC } from "@/lib/api";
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
  const { data: race } = await getApi()
    .GET("/v1/races/{season}/{round}", { params: { path: { season: Number(season), round: Number(round) } }, ...PUBLIC })
    .catch(() => ({ data: undefined }));
  const start = race?.sessions.find((s) => s.type === "R")?.starts_at ?? (race ? `${race.race_date}T23:59:59Z` : null);
  return (
    <section className="flex flex-col gap-6">
      <SavedNotice />
      <header className="flex flex-col gap-2">
        <p className="text-lg text-carbon-200">
          {race ? `${race.name}, round ` : "Round "}<span className="condensed font-bold text-carbon-50">{round}</span> of the {season} season
        </p>
        <h1 className="display text-5xl md:text-7xl">Race prediction</h1>
        <Link href={`/races/${season}/${round}`} className="inline-flex min-h-11 items-center self-start text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50">
          Race details
        </Link>
      </header>
      <PredictionView apiBaseUrl={api} season={Number(season)} round={Number(round)} raceStart={start} />
    </section>
  );
}
