"use server";

import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import type { CreateResult } from "@/components/fantasy/create-league-dialog";
import type { JoinResult } from "@/components/fantasy/join-league-form";
import { getApi } from "@/lib/api";
import { orOffline } from "@/lib/accounts";
import { auth } from "@/lib/auth";

interface Problem {
  code?: string;
  detail?: string | null;
}

async function userApi() {
  const h = await headers();
  if (!(await auth.api.getSession({ headers: h }))) redirect("/sign-in?next=/fantasy/leagues");
  const { token } = await auth.api.getToken({ headers: h });
  return getApi(token, h);
}

const problem = (error: unknown) => (error ?? {}) as Problem;

export async function createLeague(season: number, name: string): Promise<CreateResult> {
  return orOffline<CreateResult>({ ok: false, code: null, detail: "Your account can't be reached right now. Please try again later." }, async () => {
    const api = await userApi();
    const { data, error } = await api.POST("/v1/fantasy/leagues", { body: { name, season } });
    if (data) redirect(`/fantasy/leagues/${data.id}`);
    const p = problem(error);
    return { ok: false, code: p.code ?? null, detail: p.detail ?? null };
  });
}

export async function joinLeague(code: string): Promise<JoinResult> {
  return orOffline<JoinResult>({ ok: false, status: 503, code: null }, async () => {
    const api = await userApi();
    const { data, error, response } = await api.POST("/v1/fantasy/leagues/join", { body: { invite_code: code } });
    if (data) redirect(`/fantasy/leagues/${data.id}`);
    return { ok: false, status: response.status, code: problem(error).code ?? null };
  });
}

export async function removeMember(leagueId: string, userId: string, self: boolean): Promise<void> {
  const api = await userApi();
  await api.DELETE("/v1/fantasy/leagues/{league_id}/members/{user_id}", {
    params: { path: { league_id: leagueId, user_id: userId } },
  });
  if (self) redirect("/fantasy/leagues");
  revalidatePath(`/fantasy/leagues/${leagueId}`);
}
