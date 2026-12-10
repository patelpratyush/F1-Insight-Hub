import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { StrategyBuilder } from "@/components/strategy/strategy-builder";

export const metadata: Metadata = { title: "Strategy simulator" };

export default async function StrategyPage() {
  await connection(); // read API_BASE_URL at request time, not build time
  // Same source and default as the CSP connect-src in proxy.ts (see replay/[season]/[round]/page.tsx).
  const api = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return (
    <section className="space-y-6">
      <header>
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Strategy simulator</h1>
        <p className="text-carbon-200">
          Build up to six tyre strategies, drag the pit stops, and compare them over thousands of simulated races.
        </p>
        <p className="text-sm text-carbon-500">
          How it works: <Link href="/methodology#strategy" className="underline">methodology</Link>.
        </p>
      </header>
      <StrategyBuilder apiBaseUrl={api} />
    </section>
  );
}
