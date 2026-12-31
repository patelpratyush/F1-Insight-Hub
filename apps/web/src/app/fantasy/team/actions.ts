"use server";

import { headers } from "next/headers";
import type { SaveResult, TeamInput } from "@/components/fantasy/team-builder";
import { getApi } from "@/lib/api";
import { orOffline } from "@/lib/accounts";
import { auth } from "@/lib/auth";

interface Problem {
  code?: string;
  detail?: string | null;
  locks_at?: string;
}

const OFFLINE: SaveResult = {
  ok: false, status: 503, code: null, detail: "Your account can't be reached right now. Please try again later.", locks_at: null,
};

/** Saves the signed-in user's team. API errors come back as values, never as throws. */
export async function saveTeam(input: TeamInput): Promise<SaveResult> {
  return orOffline(OFFLINE, async () => {
    const h = await headers();
    if (!(await auth.api.getSession({ headers: h }))) {
      return { ok: false, status: 401, code: null, detail: "Sign in again to save your team.", locks_at: null };
    }
    const { token } = await auth.api.getToken({ headers: h });
    const { data, error, response } = await getApi(token, h).PUT("/v1/fantasy/me/team", { body: input });
    if (data) return { ok: true, state: data };
    const p = (error ?? {}) as unknown as Problem; // problem+json, not the generated 422 shape
    return { ok: false, status: response.status, code: p.code ?? null, detail: p.detail ?? null, locks_at: p.locks_at ?? null };
  });
}
