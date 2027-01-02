import { NextRequest } from "next/server";
import { afterEach, describe, expect, it } from "vitest";
import { config, proxy } from "./proxy";

const original = process.env.API_BASE_URL;
afterEach(() => {
  process.env.API_BASE_URL = original;
});

describe("proxy", () => {
  it("redirects an unauthenticated /favorites request to sign-in with next", () => {
    const res = proxy(new NextRequest("http://localhost:3000/favorites"));
    expect(res.status).toBe(307);
    const location = new URL(res.headers.get("location") ?? "");
    expect(location.pathname).toBe("/sign-in");
    expect(location.searchParams.get("next")).toBe("/favorites");
  });

  it("serves standings to signed-out visitors: they are public data", () => {
    const res = proxy(new NextRequest("http://localhost:3000/standings"));
    expect(res.headers.get("location")).toBeNull();
  });

  it.each(["/fantasy", "/settings/notifications"])("protects %s too", (path) => {
    const res = proxy(new NextRequest(`http://localhost:3000${path}`));
    expect(new URL(res.headers.get("location") ?? "").searchParams.get("next")).toBe(path);
  });

  it("lets a request with a session cookie through", () => {
    const req = new NextRequest("http://localhost:3000/favorites", {
      headers: { cookie: "better-auth.session_token=abc.def" },
    });
    const res = proxy(req);
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });

  it("does not require a session on public pages", () => {
    const res = proxy(new NextRequest("http://localhost:3000/"));
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });

  it("sets CSP from the runtime API_BASE_URL, not a build-time value", () => {
    process.env.API_BASE_URL = "https://api.runtime.example";
    const res = proxy(new NextRequest("http://localhost:3000/"));
    const csp = res.headers.get("content-security-policy") ?? "";
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("connect-src 'self' https://api.runtime.example");
    expect(csp).toContain("frame-ancestors 'none'");
  });

  it("protects every /fantasy page", () => {
    for (const path of ["/fantasy", "/fantasy/team", "/fantasy/leagues/abc"]) {
      const location = new URL(proxy(new NextRequest(`http://localhost:3000${path}`)).headers.get("location") ?? "");
      expect(location.pathname).toBe("/sign-in");
      expect(location.searchParams.get("next")).toBe(path);
    }
  });

  it("runs on pages but skips static assets", () => {
    const [matcher] = config.matcher;
    expect(matcher).toContain("_next/static");
    expect(new RegExp(`^${matcher}$`).test("/standings")).toBe(true);
    expect(new RegExp(`^${matcher}$`).test("/_next/static/chunk.js")).toBe(false);
  });
});

it("sees every page, and none of the plain files", () => {
  const runsFor = (path: string) => config.matcher.some((m) => new RegExp(`^${m}$`).test(path));
  for (const page of ["/", "/standings", "/favorites", "/settings/account", "/api/auth/get-session", "/savedish", "/modelsx"]) expect([page, runsFor(page)]).toEqual([page, true]);
  for (const file of ["/_next/static/chunks/a.js", "/images/car/ferrari.webp", "/models/car/car-low.glb", "/saved/index.json", "/saved/d/a.json", "/icons/icon-192.png", "/manifest.webmanifest", "/sw.js", "/favicon.ico"]) expect([file, runsFor(file)]).toEqual([file, false]);
});
