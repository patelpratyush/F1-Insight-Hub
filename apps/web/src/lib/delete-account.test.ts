import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// In-memory stand-in for the rateLimit table: same fixed-window rule as hitReauthCounter.
const windows = new Map<string, { start: number; count: number }>();
const WINDOW = 15 * 60 * 1000;
vi.mock("@/lib/reauth-limit", async (orig) => ({
  ...(await orig<typeof import("./reauth-limit")>()),
  hitReauthCounter: async (key: string) => {
    const now = Date.now();
    const w = windows.get(key);
    const next = !w || w.start <= now - WINDOW ? { start: now, count: 1 } : { ...w, count: w.count + 1 };
    windows.set(key, next);
    return next.count;
  },
}));

let ip = "203.0.113.1";
let userId = "u1";
const verify = vi.fn();
const signJWT = vi.fn();
const del = vi.fn();
vi.mock("next/headers", () => ({ headers: async () => new Headers({ "x-forwarded-for": `${ip}, 10.0.0.1` }) }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ unstable_rethrow: (e: Error) => { if (e.message.startsWith("REDIRECT")) throw e; },
  redirect: (to: string) => {
    throw new Error(`REDIRECT ${to}`);
  },
}));
vi.mock("@/lib/env", () => ({ env: { API_BASE_URL: "http://api.test" } }));
vi.mock("@/lib/api", () => ({ getApi: () => ({ DELETE: del }) }));
vi.mock("@/lib/auth", () => ({
  authPool: {},
  auth: {
    api: {
      getSession: async () => ({ user: { id: userId, email: `${userId}@mail.test` } }),
      signJWT: (...a: unknown[]) => signJWT(...a),
      signOut: async () => ({}),
    },
    $context: Promise.resolve({
      internalAdapter: { findAccounts: async () => [{ providerId: "credential", password: "HASH" }] },
      password: { verify: (...a: unknown[]) => verify(...a) },
    }),
  },
}));

import { deleteAccount } from "./actions";

const TOO_MANY = { ok: false, error: "Too many attempts, try again later" };

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-13T12:00:00Z"));
  windows.clear();
  ip = "203.0.113.1";
  userId = "u1";
  verify.mockReset().mockImplementation(async ({ password }: { password: string }) => password === "right-password");
  signJWT.mockReset().mockResolvedValue({ token: "jwt" });
  del.mockReset().mockResolvedValue({ response: new Response(null, { status: 202 }) });
});
afterEach(() => vi.useRealTimers());

describe("deleteAccount re-auth", () => {
  it("refuses the 6th attempt in the window without checking the password", async () => {
    for (let i = 0; i < 5; i++) {
      ip = `198.51.100.${i}`; // different IPs: only the per-user limit applies
      expect(await deleteAccount("wrong")).toEqual({ ok: false, error: "Incorrect password." });
    }
    ip = "198.51.100.99";
    expect(await deleteAccount("right-password")).toEqual(TOO_MANY);
    expect(verify).toHaveBeenCalledTimes(5);
    expect(signJWT).not.toHaveBeenCalled();
    expect(del).not.toHaveBeenCalled();
  });

  it("limits one IP across users, independently of the per-user limit", async () => {
    for (let i = 0; i < 20; i++) {
      userId = `user-${i % 5}`; // 4 attempts per user: under the per-user cap
      expect(await deleteAccount("wrong")).toEqual({ ok: false, error: "Incorrect password." });
    }
    userId = "fresh-user";
    expect(await deleteAccount("right-password")).toEqual(TOO_MANY);
    expect(verify).toHaveBeenCalledTimes(20);
    ip = "192.0.2.7"; // another address is unaffected
    await expect(deleteAccount("right-password")).rejects.toThrow("REDIRECT /?account=deleted");
  });

  it("accepts the right password once the window has passed, with a 5-minute re-auth token and no new session", async () => {
    for (let i = 0; i < 6; i++) await deleteAccount("wrong");
    expect(await deleteAccount("right-password")).toEqual(TOO_MANY);
    vi.advanceTimersByTime(WINDOW + 1000);
    await expect(deleteAccount("right-password")).rejects.toThrow("REDIRECT /?account=deleted");
    const payload = signJWT.mock.calls[0]?.[0].body.payload;
    expect(payload).toEqual({ sub: "u1", reauth: "account-delete", exp: Math.floor(Date.now() / 1000) + 300 });
    expect(del).toHaveBeenCalledWith("/v1/account", {});
  });
});
