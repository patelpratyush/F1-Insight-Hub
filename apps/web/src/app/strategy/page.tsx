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
    <section className="space-y-8">
      <header className="space-y-3">
        <h1 className="display text-5xl md:text-7xl">Strategy simulator</h1>
        <p className="max-w-2xl text-lg text-carbon-200">
          Build up to six tyre strategies, drag the pit stops, and compare them over thousands of simulated races.
        </p>
        <p className="text-[15px] text-carbon-200">
          How it works: <Link href="/methodology#strategy" className="underline underline-offset-4 hover:text-carbon-50">methodology</Link>.
        </p>
      </header>
      <StrategyBuilder apiBaseUrl={api} />
    </section>
  );
}
