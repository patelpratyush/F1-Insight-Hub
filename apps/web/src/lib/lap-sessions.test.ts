import { beforeEach, expect, it, vi } from "vitest";
import { lapSessions } from "./lap-sessions";

const GET = vi.fn();
vi.mock("@/lib/api", () => ({ PUBLIC: {}, getApi: () => ({ GET }) }));
const January = new Date("2027-01-04T10:00:00Z");
const asked = () => GET.mock.calls.map((c) => c[1].params.query.season);
const answers = (by: Record<number, unknown[]>, status = 200) =>
  GET.mockImplementation(async (_: string, { params }: { params: { query: { season: number } } }) => ({
    data: by[params.query.season], response: new Response(null, { status, headers: { "content-type": status < 400 ? "application/json" : "application/problem+json" } }),
  }));
beforeEach(() => { GET.mockReset(); }); // a returned mock would be called as a clean-up

it("opens on last season until the new one has run something", async () => {
  answers({ 2027: [], 2026: ["Abu Dhabi"] });
  expect(await lapSessions(undefined, January)).toMatchObject({ season: 2026, data: ["Abu Dhabi"], seasons: [2027, 2026, 2025, 2024, 2023] });
  answers({ 2026: ["Abu Dhabi"] }); // the saved data has never heard of 2027
  expect(await lapSessions("nonsense", January)).toMatchObject({ season: 2026 });
  answers({ 2027: ["Melbourne"], 2026: ["Abu Dhabi"] });
  expect(await lapSessions(undefined, January)).toMatchObject({ season: 2027 });
});

it("shows the season that was asked for, even if it is empty", async () => {
  answers({ 2027: [], 2026: ["Abu Dhabi"] });
  expect(await lapSessions("2027", January)).toMatchObject({ season: 2027, data: [] });
  expect(asked()).toEqual([2027]);
});

it("doesn't look further when telemetry is switched off", async () => {
  answers({}, 503);
  expect(await lapSessions(undefined, January)).toMatchObject({ season: 2027, disabled: true });
  expect(asked()).toEqual([2027]);
});
