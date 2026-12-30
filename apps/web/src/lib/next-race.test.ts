import { describe, expect, it } from "vitest";
import type { RaceSummary } from "@f1/contract";
import { notStarted, pickNextRace, upcomingRace } from "./next-race";

const race = (round: number, starts_at: string): RaceSummary => ({
  season: 2026, round, name: `R${round}`, race_date: starts_at.slice(0, 10), circuit: null,
  sessions: [{ type: "R", starts_at, status: "scheduled" }],
});
const races = [race(1, "2026-03-08T04:00:00Z"), race(2, "2026-03-15T07:00:00Z")];

describe("upcomingRace", () => {
  it("finds the first race still to run", () => expect(upcomingRace(races, new Date("2026-03-10T00:00:00Z"))?.round).toBe(2));
  it("is null once the season is over, unlike pickNextRace", () => {
    const after = new Date("2026-12-01T00:00:00Z");
    expect(upcomingRace(races, after)).toBeNull();
    expect(pickNextRace(races, after)?.round).toBe(2);
  });
});

describe("notStarted", () => {
  it("is true only before the first session of the season", () => {
    expect(notStarted(races, new Date("2026-01-04T00:00:00Z"))).toBe(true);
    expect(notStarted(races, new Date("2026-03-09T00:00:00Z"))).toBe(false);
    expect(notStarted([], new Date("2026-01-04T00:00:00Z"))).toBe(false);
  });
});
