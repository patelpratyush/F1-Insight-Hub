import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { NeedsLiveService } from "@/components/live-only";
import { CreateLeagueDialog } from "@/components/fantasy/create-league-dialog";
import { JoinLeagueForm } from "@/components/fantasy/join-league-form";
import { LeagueList } from "@/components/fantasy/league-card";
import { getApi } from "@/lib/api";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { createLeague, joinLeague } from "./actions";

export const metadata: Metadata = { title: "Fantasy leagues" };

export default async function LeaguesPage({
  searchParams,
}: {
  searchParams: Promise<{ join?: string; season?: string }>;
}) {
  const h = await headers();
  if (!(await currentSession(h))) redirect("/sign-in?next=/fantasy/leagues");
  const { join, season } = await searchParams;
  const year = season && /^\d{4}$/.test(season) ? Number(season) : new Date().getUTCFullYear();
  const { token } = await auth.api.getToken({ headers: h });
  const { data } = await getApi(token, h).GET("/v1/fantasy/leagues", { cache: "no-store" }).catch(() => ({ data: undefined }));
  return (
    <section className="space-y-6">
      <header className="flex items-end justify-between">
        <h1 className="font-[var(--font-display)] text-4xl font-bold">Leagues</h1>
        <CreateLeagueDialog create={createLeague.bind(null, year)} />
      </header>
      <JoinLeagueForm join={joinLeague} initialCode={(join ?? "").slice(0, 20)} />
      {data ? <LeagueList leagues={data} /> : <NeedsLiveService what="Leagues" why="Teams, scores and leagues belong to your account, so there is no saved copy of them." />}
    </section>
  );
}
