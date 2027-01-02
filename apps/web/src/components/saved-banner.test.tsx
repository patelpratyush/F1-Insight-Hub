import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { browserApi, forgetAnswers } from "@/lib/browser-api";
import { useApiReturned } from "@/lib/saved-state";
import { AgeCheck, BrowserSavedBanner, SavedPageBanner } from "./saved-banner";

const refresh = vi.hoisted(() => vi.fn());
const router = vi.hoisted(() => ({ refresh }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const NOW = Date.parse("2027-01-01T12:00:00Z");
const API = "http://api.test";
beforeEach(() => void vi.useFakeTimers({ now: NOW }));
afterEach(() => void (vi.useRealTimers(), vi.unstubAllGlobals(), refresh.mockClear(), forgetAnswers()));
const pass = (s: number) => act(() => vi.advanceTimersByTimeAsync(s * 1000));
const old = new Date(NOW - 3 * 3_600_000).toISOString();

it("a page made from saved data says from when, and asks for a new one until it is gone", async () => {
  const { unmount } = render(<SavedPageBanner at="2026-12-31T20:05:00+00:00" />);
  expect(screen.getByRole("status")).toHaveTextContent("Showing saved data from 31 December 2026, 20:05 UTC.");
  await pass(45);
  expect(refresh).toHaveBeenCalledTimes(1);
  unmount();
  await pass(3_600);
  expect(refresh).toHaveBeenCalledTimes(1);
});

it("a recent page asks nothing", async () => {
  const ask = vi.fn();
  vi.stubGlobal("fetch", ask);
  render(<AgeCheck at={new Date(NOW - 10 * 60_000).toISOString()} apiBaseUrl={API} />);
  await pass(3_600);
  expect(ask).not.toHaveBeenCalled();
});

it("an old page is replaced when the API is there, without a word", async () => {
  const ask = vi.fn(async () => Response.json({}));
  vi.stubGlobal("fetch", ask);
  render(<AgeCheck at={old} apiBaseUrl={API} />);
  await pass(3_600);
  expect(ask).toHaveBeenCalledTimes(1);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("status")).toBeNull();
});

it("an old page says how old it is when the API isn't there, until it is", async () => {
  let up = false;
  vi.stubGlobal("fetch", vi.fn(async () => (up ? Response.json({}) : Promise.reject(new TypeError("blocked")))));
  render(<AgeCheck at={old} apiBaseUrl={API} />);
  await pass(0);
  expect(screen.getByRole("status")).toHaveTextContent("1 January 2027, 09:00 UTC");
  expect(refresh).not.toHaveBeenCalled();
  up = true;
  await pass(45);
  expect(screen.queryByRole("status")).toBeNull();
  expect(refresh).toHaveBeenCalledTimes(1);
});

it("data the browser loaded is marked as saved, and loaded anew when the API is back", async () => {
  let up = true;
  const ask = vi.fn(async (input: RequestInfo | URL) => {
    if (!String(input instanceof Request ? input.url : input).startsWith(API)) return new Response(null, { status: 404 }); // no copies with this site
    return up ? Response.json([]) : Promise.reject(new TypeError("blocked"));
  });
  vi.stubGlobal("fetch", ask);
  const reload = vi.fn();
  const Page = () => { useApiReturned(reload); return <BrowserSavedBanner />; };
  render(<Page />);
  const load = () => act(async () => void (await browserApi(API).GET("/v1/calendar", { params: { query: {} } })));
  await load();
  expect(screen.queryByRole("status")).toBeNull();
  up = false;
  await pass(60);
  await load();
  expect(screen.getByRole("status")).toHaveTextContent("1 January 2027, 12:00 UTC");
  up = true;
  await pass(45);
  expect(screen.queryByRole("status")).toBeNull();
  expect(reload).toHaveBeenCalledTimes(1);
  await pass(3_600);
  expect(reload).toHaveBeenCalledTimes(1);
});
