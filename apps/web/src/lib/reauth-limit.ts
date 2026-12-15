import { randomUUID } from "node:crypto";
import { authPool } from "./auth";

export const REAUTH_WINDOW_MS = 15 * 60 * 1000;
export const REAUTH_MAX_PER_USER = 5;
// Higher than the per-user cap so a shared NAT/office address is not locked out by one user.
export const REAUTH_MAX_PER_IP = 20;

/** Client IP for limiting: first x-forwarded-for entry (set by Vercel's edge), else x-real-ip. */
export function clientIp(h: Headers): string {
  return h.get("x-forwarded-for")?.split(",")[0]?.trim() || h.get("x-real-ip")?.trim() || "unknown";
}

/** Counts one attempt for `key` in a fixed window and returns the count so far. Stored in
 * Better Auth's own `rateLimit` table (rateLimit.storage = "database"): the web has no Redis
 * client, the server cannot reach the memory limiter, and the table is shared by every
 * instance. Our keys are prefixed `reauth:` so they never collide with Better Auth's; for them
 * `lastRequest` holds the window start (ms). One atomic upsert, so concurrent attempts count. */
export async function hitReauthCounter(key: string, now = Date.now()): Promise<number> {
  const { rows } = await authPool.query<{ count: number }>(
    `insert into "rateLimit" (id, key, count, "lastRequest") values ($1, $2, 1, $3)
     on conflict (key) do update set
       count = case when "rateLimit"."lastRequest" <= $3 - $4 then 1 else "rateLimit".count + 1 end,
       "lastRequest" = case when "rateLimit"."lastRequest" <= $3 - $4 then $3 else "rateLimit"."lastRequest" end
     returning count`,
    [randomUUID(), key, now, REAUTH_WINDOW_MS],
  );
  return Number(rows[0]?.count ?? Number.POSITIVE_INFINITY);
}
