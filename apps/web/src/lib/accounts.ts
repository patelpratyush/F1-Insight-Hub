import { headers } from "next/headers";
import { unstable_rethrow } from "next/navigation";
import { auth, authPool } from "./auth";
import { env } from "./env";

const KEEP_MS = { up: 60_000, down: 10_000 };
/** Long enough for a sleeping free database to wake, short enough not to leave a visitor guessing. */
const WAIT_MS = 6_000;
let known: { answer: Promise<boolean>; until: number } | null = null;

async function ask(): Promise<boolean> {
  let timer: NodeJS.Timeout | undefined;
  try {
    const late = new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error("no answer in time")), WAIT_MS); });
    // Reads no row; it fails as well when the sign-in tables aren't there.
    await Promise.race([authPool.query('select 1 from "user" limit 0'), late]);
    return true;
  } catch (e) {
    console.warn("accounts can't be reached:", e instanceof Error ? e.message : "unknown");
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/** Whether signing in can work right now. The answer is shared for a short while, so visitors don't each wait for it. */
export async function accountsUp(now = Date.now()): Promise<boolean> {
  if (!env.AUTH_DATABASE_URL) return false;
  if (!known || now > known.until) {
    const mine = { answer: ask(), until: now + WAIT_MS };
    known = mine;
    mine.until = now + KEEP_MS[(await mine.answer) ? "up" : "down"];
  }
  return known.answer;
}

/** The signed-in viewer, or null: also when accounts can't be reached, because the sign-in page then says so. */
export async function currentSession(h?: Headers) {
  return auth.api.getSession({ headers: h ?? (await headers()) }).catch(() => null);
}

/** For actions: an outage of the accounts or the API becomes the answer `offline` instead of a crashed page. */
export async function orOffline<T>(offline: T, work: () => Promise<T>): Promise<T> {
  try {
    return await work();
  } catch (e) {
    unstable_rethrow(e); // redirects travel as errors
    console.error("account action failed:", e instanceof Error ? e.message : "unknown");
    return offline;
  }
}
