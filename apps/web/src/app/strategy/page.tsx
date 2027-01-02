import type { Metadata } from "next";
import Link from "@/components/link";
import { connection } from "next/server";
import { getApi, PUBLIC } from "@/lib/api";
import { SavedNotice } from "@/components/saved-notice";
import { StrategyBuilder } from "@/components/strategy/strategy-builder";

export const metadata: Metadata = { title: "Strategy simulator" };

export default async function StrategyPage() {
  await connection(); // read API_BASE_URL at request time, not build time
  // Same source and default as the CSP connect-src in proxy.ts (see replay/[season]/[round]/page.tsx).
  const api = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  // The circuit list only fills in a few defaults: the simulator works without it.
  const { data } = await getApi().GET("/v1/calendar", { params: { query: {} }, ...PUBLIC }).catch(() => ({ data: undefined }));
  const races = (data ?? []).map(({ season, round, name }) => ({ season, round, name }));
  return (
    <section className="space-y-8">
      <header className="space-y-3">
        <h1 className="display text-5xl md:text-7xl">Strategy simulator</h1>
        <p className="max-w-2xl text-lg text-carbon-200">
          Build up to six tyre strategies, drag the pit stops, and compare them over thousands of simulated races and lap by lap.
        </p>
        <p className="text-[15px] text-carbon-200">
          How it works: <Link href="/methodology#strategy" className="underline underline-offset-4 hover:text-carbon-50">methodology</Link>.
        </p>
      </header>
      <SavedNotice />
      <StrategyBuilder apiBaseUrl={api} races={races} />
    </section>
  );
}
