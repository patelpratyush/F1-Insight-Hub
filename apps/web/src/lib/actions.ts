"use server";
// Browser writes go through these actions so the API JWT never reaches client JS,
// and Next's server-action origin check covers CSRF.
import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import type { components } from "@f1/contract";
import { auth } from "./auth";
import { getApi } from "./api";
import { env } from "./env";

export type ActionResult = { ok: true } | { ok: false; error: string };
type Kind = "driver" | "team" | "race";

const KINDS = new Set<string>(["driver", "team", "race"]);
const REF = /^[A-Za-z0-9_-]{1,64}$/;
const SIGNED_OUT: ActionResult = { ok: false, error: "Sign in again to save changes." };

async function userApi() {
  const h = await headers();
  if (!(await auth.api.getSession({ headers: h }))) return null;
  const { token } = await auth.api.getToken({ headers: h });
  return getApi(token);
}

const result = (response: Response, error: string): ActionResult =>
  response.ok ? { ok: true } : { ok: false, error };

export async function toggleFavorite(kind: Kind, ref: string, on: boolean): Promise<ActionResult> {
  if (!KINDS.has(kind) || typeof ref !== "string" || !REF.test(ref)) return { ok: false, error: "Invalid favorite." };
  const api = await userApi();
  if (!api) return SIGNED_OUT;
  const params = { params: { path: { kind, ref } } };
  const { response } = on
    ? await api.PUT("/v1/favorites/{kind}/{ref}", params)
    : await api.DELETE("/v1/favorites/{kind}/{ref}", params);
  if (response.ok) revalidatePath("/favorites");
  return result(response, "Couldn't update favorites.");
}

export async function saveNotificationPrefs(
  prefs: components["schemas"]["NotificationPrefsIn"],
): Promise<ActionResult> {
  const api = await userApi();
  if (!api) return SIGNED_OUT;
  // The API validates every field (timezone, HH:MM, quiet-hours pair).
  const { response } = await api.PUT("/v1/notifications/prefs", { body: prefs });
  return result(response, "Couldn't save your settings.");
}

export async function savePushSubscription(sub: PushSubscriptionJSON): Promise<ActionResult> {
  const { endpoint, keys } = sub ?? {};
  if (typeof endpoint !== "string" || typeof keys?.p256dh !== "string" || typeof keys.auth !== "string") {
    return { ok: false, error: "Invalid push subscription." };
  }
  const api = await userApi();
  if (!api) return SIGNED_OUT;
  const { response } = await api.POST("/v1/notifications/push/subscribe", {
    body: { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } },
  });
  return result(response, "Couldn't enable push on this device.");
}

export async function removePushSubscription(endpoint: string): Promise<ActionResult> {
  if (typeof endpoint !== "string") return { ok: false, error: "Invalid endpoint." };
  const api = await userApi();
  if (!api) return SIGNED_OUT;
  const { response } = await api.DELETE("/v1/notifications/push/subscribe", { body: { endpoint } });
  return result(response, "Couldn't disable push on this device.");
}

/** Public: the API always answers the same generic message, so the result is not surfaced. */
export async function oneClickUnsubscribe(token: string): Promise<void> {
  if (typeof token !== "string" || token.length === 0) return;
  await fetch(`${env.API_BASE_URL}/v1/notifications/unsubscribe`, {
    method: "POST",
    body: new URLSearchParams({ token: token.slice(0, 4096) }),
  });
}
