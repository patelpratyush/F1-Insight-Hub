import type { Metadata } from "next";
import Link from "@/components/link";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { NeedsLiveService } from "@/components/live-only";
import { Leaderboard } from "@/components/fantasy/leaderboard";
import { getApi } from "@/lib/api";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";

export const metadata: Metadata = { title: "Fantasy" };

export default async function FantasyPage({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const h = await headers();
  if (!(await currentSession(h))) redirect("/sign-in?next=/fantasy");
  const { season } = await searchParams;
  const year = season && /^\d{4}$/.test(season) ? Number(season) : new Date().getUTCFullYear();
  const { token } = await auth.api.getToken({ headers: h });
  const { data: board, response } = await getApi(token, h).GET("/v1/fantasy/leaderboard", {
    params: { query: { season: year } },
    cache: "no-store",
  }).catch(() => ({ data: undefined, response: null }));
  const down = !response || response.status >= 500;
  const link = "rounded-md border border-carbon-700 px-4 py-2 text-sm hover:bg-carbon-800";
  return (
    <section className="space-y-6">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">Fantasy {year}</h1>
      <nav aria-label="Fantasy" className="flex gap-2">
        <Link href="/fantasy/team" className={link}>My team</Link>
        <Link href="/fantasy/leagues" className={link}>Leagues</Link>
      </nav>
      <div className="space-y-2">
        <h2 className="font-semibold">Global leaderboard</h2>
        {board ? <Leaderboard board={board} /> : down ? <NeedsLiveService what="Fantasy" why="Teams, scores and leagues belong to your account, so there is no saved copy of them." /> : <p className="text-carbon-200">No scores yet</p>}
      </div>
    </section>
  );
}
