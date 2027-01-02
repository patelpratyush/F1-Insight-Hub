import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { NeedsLiveService } from "@/components/live-only";
import { TeamBuilder } from "@/components/fantasy/team-builder";
import { getApi } from "@/lib/api";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { saveTeam } from "./actions";

export const metadata: Metadata = { title: "Your fantasy team" };

export default async function FantasyTeamPage({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const h = await headers();
  const session = await currentSession(h);
  if (!session) redirect("/sign-in?next=/fantasy/team");
  const { season } = await searchParams;
  const year = season && /^\d{4}$/.test(season) ? Number(season) : new Date().getUTCFullYear();
  const { token } = await auth.api.getToken({ headers: h });
  const { data, response } = await getApi(token, h).GET("/v1/fantasy/me/team", {
    params: { query: { season: year } },
    cache: "no-store",
  }).catch(() => ({ data: undefined, response: null }));
  return (
    <section className="space-y-4">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">My team {year}</h1>
      {data && data.prices.drivers.length > 0 ? (
        <TeamBuilder state={data} serverDate={response?.headers.get("date") ?? null} save={saveTeam} />
      ) : !response || response.status >= 500 ? (
        <NeedsLiveService what="Your team" why="Teams, scores and leagues belong to your account, so there is no saved copy of them." />
      ) : (
        <p className="text-carbon-200">Fantasy opens once this season&apos;s prices are published.</p>
      )}
    </section>
  );
}
