import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DriverStanding } from "@/lib/home";
import type { RaceSummary } from "@f1/contract";

// What the API answers, by path and season. Anything missing is an outage of that one answer.
const answers: Record<string, unknown> = {};
vi.mock("@/lib/api", () => ({
  PUBLIC: {}, savedAt: () => null, writtenAt: () => null,
  getApi: () => ({ GET: async (path: string, o: { params: { query: { season?: number } } }) => ({ data: answers[`${path}${o.params.query.season ?? ""}`] }) }),
}));
vi.mock("@/components/account-deleted-notice", () => ({ AccountDeletedNotice: () => null }));
import Home from "./page";

const START = Date.parse("2026-12-06T13:00:00Z");
const MIN = 60_000, HOUR = 60 * MIN, DAY = 24 * HOUR;
const race = (season: number, round: number, at: number, status: string): RaceSummary => ({
  season, round, name: `GP ${season}-${round}`, race_date: new Date(at).toISOString().slice(0, 10), circuit: null,
  sessions: [{ type: "Q", starts_at: new Date(at - DAY).toISOString(), status }, { type: "R", starts_at: new Date(at).toISOString(), status }],
});
const standings = (season: number, round: number) =>
  [["Kimi", "Antonelli", 442], ["Max", "Verstappen", 341]].map(([given_name, family_name, points], i) => ({
    season, round, position: i + 1, points, wins: 5, updated_at: "2026-12-06T18:00:00Z",
    driver: { id: `${i}`, ref: `d${i}`, code: null, given_name, family_name, number: 12 + i }, team: { id: "t", ref: "mercedes", name: "Mercedes" },
  })) as unknown as DriverStanding[];

/** The home page at a moment: who is called what, and what the race card says. */
async function home(at: number, data: Record<string, unknown>) {
  vi.useFakeTimers({ now: at, toFake: ["Date"] });
  for (const key of Object.keys(answers)) delete answers[key];
  Object.assign(answers, data);
  const { container, unmount } = render(await Home());
  const text = container.textContent ?? "";
  const title = screen.queryByRole("heading", { name: /standings/i })?.textContent ?? null;
  unmount();
  return { text, title, champion: /(\d{4}) world champion/.exec(text)?.[1] ?? null };
}
afterEach(() => vi.useRealTimers());

const season = (last: string) => [race(2026, 1, START - 7 * DAY, "finished"), race(2026, 2, START, last)];
const during = (last: string, round: number) => ({ "/v1/calendar": season(last), "/v1/standings/drivers": standings(2026, round) });

describe("the last race of a season", () => {
  it.each([
    ["an hour before it", -HOUR, "scheduled", 1, /Starts in 1h 0m/],
    ["ten minutes after the start, before any job has looked", 10 * MIN, "scheduled", 1, /R under way/],
    ["while a job calls it live", HOUR, "live", 1, /Live now/],
    ["hours later, with the job late", 5 * HOUR, "scheduled", 1, /Results follow/],
    ["when it is over but the standings are still those of the race before", 5 * HOUR, "finished", 1, /Season complete/],
  ])("names no champion %s", async (_, offset, status, round, card) => {
    const page = await home(START + offset, during(status, round));
    expect(page.champion).toBeNull();
    expect(page.title).not.toMatch(/Final/);
    expect(page.text).toMatch(/Leading the 2026 championship/);
    expect(page.text).toMatch(card);
  });

  it("names the champion once the standings count it", async () => {
    const page = await home(START + 6 * HOUR, during("finished", 2));
    expect(page.champion).toBe("2026");
    expect(page.title).toMatch(/Final/);
    expect(page.text).toMatch(/Off-season/);
  });
});

it("a race in mid-season stays the current one while it is run, then the next one counts down", async () => {
  const data = { "/v1/calendar": [race(2026, 1, START, "scheduled"), race(2026, 2, START + 7 * DAY, "scheduled")], "/v1/standings/drivers": standings(2026, 1) };
  expect((await home(START + HOUR, data)).text).toMatch(/Round 1GP 2026-1R under way/);
  expect((await home(START + 4 * HOUR, data)).text).toMatch(/Round 2GP 2026-2Q/);
});

describe("from one season to the next", () => {
  const FIRST = Date.parse("2027-03-07T04:00:00Z");
  const next = (status: string) => ({ "/v1/calendar": [race(2027, 1, FIRST, status), race(2027, 2, FIRST + 7 * DAY, "scheduled")], "/v1/calendar2026": season("finished"), "/v1/standings/drivers": standings(2026, 2) });
  it.each([["in January", FIRST - 60 * DAY, /Round 1/], ["during the first race", FIRST + HOUR, /R under way/], ["after it, before its standings", FIRST + 5 * HOUR, /Round 2/]])("the champion stays the champion %s", async (_, at, card) => {
    const page = await home(at, next("scheduled"));
    expect(page.champion).toBe("2026");
    expect(page.text).toMatch(card);
    expect(page.text).not.toMatch(/Leading the 2026|Off-season/);
  });
  it("then somebody leads the new one", async () => {
    const page = await home(FIRST + DAY, { ...next("finished"), "/v1/standings/drivers": standings(2027, 1) });
    expect(page.champion).toBeNull();
    expect(page.text).toMatch(/Leading the 2027 championship/);
  });
});

describe("missing data", () => {
  it.each([
    ["the old season's calendar", { "/v1/calendar": [race(2027, 1, START + 90 * DAY, "scheduled")], "/v1/standings/drivers": standings(2026, 2) }, /First in the 2026 standings/],
    ["the old season's last result", { "/v1/calendar": [race(2027, 1, START + 90 * DAY, "scheduled")], "/v1/calendar2026": season("finished"), "/v1/standings/drivers": standings(2026, 1) }, /First in the 2026 standings/],
    ["the calendar", { "/v1/standings/drivers": standings(2026, 2) }, /First in the 2026 standings/],
    ["the sessions of the last race", { "/v1/calendar": [race(2026, 1, START - 7 * DAY, "finished"), { ...race(2026, 2, START, "finished"), sessions: [] }], "/v1/standings/drivers": standings(2026, 1) }, /Leading the 2026 championship/],
  ])("without %s nobody is called champion", async (_, data, says) => {
    const page = await home(START + 5 * HOUR, data);
    expect(page.champion).toBeNull();
    expect(page.text).toMatch(says);
  });
  it("without standings the page still opens", async () => {
    expect((await home(START, { "/v1/calendar": season("scheduled") })).text).toMatch(/Insight Hub/);
  });
});
