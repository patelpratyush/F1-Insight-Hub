"use server";
// Browser writes go through these actions so the API JWT never reaches client JS,
// and Next's server-action origin check covers CSRF.
import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import type { components } from "@f1/contract";
import { orOffline } from "./accounts";
import { auth } from "./auth";
import { getApi } from "./api";
import { clientIpHeaders } from "./client-ip";
import { env } from "./env";
import { REAUTH_MAX_PER_IP, REAUTH_MAX_PER_USER, clientIp, hitReauthCounter } from "./reauth-limit";

export type ActionResult = { ok: true } | { ok: false; error: string };
type Kind = "driver" | "team" | "race";

const KINDS = new Set<string>(["driver", "team", "race"]);
const REF = /^[A-Za-z0-9_-]{1,64}$/;
const SIGNED_OUT: ActionResult = { ok: false, error: "Sign in again to save changes." };
const OFFLINE: ActionResult = { ok: false, error: "Your account can't be reached right now. Please try again later." };

async function userApi() {
  const h = await headers();
  if (!(await auth.api.getSession({ headers: h }))) return null;
  const { token } = await auth.api.getToken({ headers: h });
  return getApi(token, h);
}

const result = (response: Response, error: string): ActionResult =>
  response.ok ? { ok: true } : { ok: false, error };

export async function toggleFavorite(kind: Kind, ref: string, on: boolean): Promise<ActionResult> {
  return orOffline(OFFLINE, async () => {
    if (!KINDS.has(kind) || typeof ref !== "string" || !REF.test(ref)) return { ok: false, error: "Invalid favorite." };
    const api = await userApi();
    if (!api) return SIGNED_OUT;
    const params = { params: { path: { kind, ref } } };
    const { response } = on
      ? await api.PUT("/v1/favorites/{kind}/{ref}", params)
      : await api.DELETE("/v1/favorites/{kind}/{ref}", params);
    if (response.ok) revalidatePath("/favorites");
    return result(response, "Couldn't update favorites.");
  });
}

export async function saveNotificationPrefs(
  prefs: components["schemas"]["NotificationPrefsIn"],
): Promise<ActionResult> {
  return orOffline(OFFLINE, async () => {
    const api = await userApi();
    if (!api) return SIGNED_OUT;
    // The API validates every field (timezone, HH:MM, quiet-hours pair).
    const { response } = await api.PUT("/v1/notifications/prefs", { body: prefs });
    return result(response, "Couldn't save your settings.");
  });
}

export async function savePushSubscription(sub: PushSubscriptionJSON): Promise<ActionResult> {
  return orOffline(OFFLINE, async () => {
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
  });
}

export async function removePushSubscription(endpoint: string): Promise<ActionResult> {
  return orOffline(OFFLINE, async () => {
    if (typeof endpoint !== "string") return { ok: false, error: "Invalid endpoint." };
    const api = await userApi();
    if (!api) return SIGNED_OUT;
    const { response } = await api.DELETE("/v1/notifications/push/subscribe", { body: { endpoint } });
    return result(response, "Couldn't disable push on this device.");
  });
}

/** Public: the API always gives the same generic answer, so only whether it could be reached is passed on. */
export async function oneClickUnsubscribe(token: string): Promise<boolean> {
  if (typeof token !== "string" || token.length === 0) return true;
  const response = await fetch(`${env.API_BASE_URL}/v1/notifications/unsubscribe`, {
    method: "POST",
    headers: clientIpHeaders(await headers(), env.INTERNAL_PROXY_SECRET),
    body: new URLSearchParams({ token: token.slice(0, 4096) }),
  }).catch(() => null);
  return response !== null && response.status < 500 && response.status !== 404; // a dead host answers 404
}

const TOO_MANY: ActionResult = { ok: false, error: "Too many attempts, try again later" };
const WRONG_PASSWORD: ActionResult = { ok: false, error: "Incorrect password." };

/** Re-checks the password (rate limited per user and per IP), deletes the account through the
 * api with a dedicated short-lived re-auth token, then signs out and goes home. No new session
 * is made: the password is verified against the stored credential hash. */
export async function deleteAccount(password: string): Promise<ActionResult> {
  return orOffline(OFFLINE, async () => {
    if (typeof password !== "string" || password.length === 0) return { ok: false, error: "Enter your password." };
    const h = await headers();
    const session = await auth.api.getSession({ headers: h });
    if (!session) return SIGNED_OUT;
    const { user } = session;
    // auth.api calls skip Better Auth's HTTP limiter, so this action limits guesses itself,
    // before the password is looked at.
    const [perUser, perIp] = await Promise.all([
      hitReauthCounter(`reauth:user:${user.id}`),
      hitReauthCounter(`reauth:ip:${clientIp(h)}`),
    ]);
    if (perUser > REAUTH_MAX_PER_USER || perIp > REAUTH_MAX_PER_IP) return TOO_MANY;
    const ctx = await auth.$context;
    const hash = (await ctx.internalAdapter.findAccounts(user.id)).find((a) => a.providerId === "credential")?.password;
    if (!hash || !(await ctx.password.verify({ hash, password }))) return WRONG_PASSWORD;
    // Only this action mints a token with the `reauth` claim, and only after the password check;
    // session tokens (getToken) never carry it, so a stolen session alone cannot delete.
    const { token } = await auth.api.signJWT({
      body: { payload: { sub: user.id, reauth: "account-delete", exp: Math.floor(Date.now() / 1000) + 5 * 60 } },
    });
    const { response } = await getApi(token, h).DELETE("/v1/account", {});
    if (!response.ok) return { ok: false, error: "Couldn't delete your account. Try again." };
    // The api already revoked every session; this just clears the cookies.
    await auth.api.signOut({ headers: h }).catch(() => undefined);
    redirect("/?account=deleted");
  });
}
