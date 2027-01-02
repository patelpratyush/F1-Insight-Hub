import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { Button } from "@f1/ui";
import { NeedsLiveService } from "@/components/live-only";
import { Leaderboard } from "@/components/fantasy/leaderboard";
import { LeagueInvite } from "@/components/fantasy/league-card";
import { getApi } from "@/lib/api";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { env } from "@/lib/env";
import { removeMember } from "../actions";

export const metadata: Metadata = { title: "Fantasy league" };

export default async function LeaguePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const h = await headers();
  const session = await currentSession(h);
  if (!session) redirect(`/sign-in?next=/fantasy/leagues/${id}`);
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound();
  const { token } = await auth.api.getToken({ headers: h });
  const api = getApi(token, h);
  const { data: league, response } = await api.GET("/v1/fantasy/leagues/{league_id}", {
    params: { path: { league_id: id } },
    cache: "no-store",
  }).catch(() => ({ data: undefined, response: null }));
  if (!response || response.status >= 500) {
    return <NeedsLiveService what="This league" why="Teams, scores and leagues belong to your account, so there is no saved copy of them." />;
  }
  if (!league) notFound(); // non-members get the same 404 as a missing league
  const { data: board } = await api.GET("/v1/fantasy/leaderboard", {
    params: { query: { season: league.season, scope: `league:${league.id}` } },
    cache: "no-store",
  });
  const me = session.user.id;
  return (
    <section className="space-y-6">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">{league.name}</h1>
      <LeagueInvite league={league} origin={env.BETTER_AUTH_URL} />
      <div className="grid gap-6 md:grid-cols-[1fr_18rem]">
        <div className="space-y-2">
          <h2 className="font-semibold">Leaderboard</h2>
          {board ? <Leaderboard board={board} /> : <p className="text-carbon-200">No scores yet</p>}
        </div>
        <div className="space-y-2">
          <h2 className="font-semibold">Members ({league.member_count}/{league.max_members})</h2>
          <ul className="space-y-1">
            {league.members.map((m, i) => {
              const label = m.team_name ?? "No team yet";
              // A former player (deleted account) has no id, so it cannot be removed.
              const userId = m.user_id;
              const canRemove = league.is_owner && !m.is_owner && userId !== null;
              const canLeave = userId === me && !m.is_owner;
              return (
                <li key={userId ?? `former-${i}`} className="flex items-center justify-between text-sm">
                  <span>
                    {label}
                    {m.is_owner ? <span className="ml-2 rounded bg-carbon-700 px-1.5 text-xs">Owner</span> : null}
                  </span>
                  {userId !== null && (canLeave || canRemove) ? (
                    <form action={removeMember.bind(null, league.id, userId, canLeave)}>
                      <Button type="submit" variant="ghost" size="sm" aria-label={canLeave ? "Leave league" : `Remove ${label}`}>
                        {canLeave ? "Leave" : "Remove"}
                      </Button>
                    </form>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
