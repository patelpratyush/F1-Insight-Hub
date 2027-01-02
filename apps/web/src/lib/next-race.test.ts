import { describe, expect, it } from "vitest";
import type { RaceSummary } from "@f1/contract";
import { notStarted, pickNextRace, seasonOver, upcomingRace } from "./next-race";

const race = (round: number, starts_at: string): RaceSummary => ({
  season: 2026, round, name: `R${round}`, race_date: starts_at.slice(0, 10), circuit: null,
  sessions: [{ type: "R", starts_at, status: "scheduled" }],
});
const races = [race(1, "2026-03-08T04:00:00Z"), race(2, "2026-03-15T07:00:00Z")];

describe("upcomingRace", () => {
  it("finds the first race still to run", () => expect(upcomingRace(races, new Date("2026-03-10T00:00:00Z"))?.round).toBe(2));
  it("stays with a race while it is run, although no job has said so yet", () => {
    expect(upcomingRace(races, new Date("2026-03-08T05:30:00Z"))?.round).toBe(1);
    expect(upcomingRace(races, new Date("2026-03-08T07:30:00Z"))?.round).toBe(2);
  });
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

describe("seasonOver", () => {
  const [during, after] = [new Date("2026-03-15T08:00:00Z"), new Date("2026-03-15T12:00:00Z")];
  it("waits for the last race to end and for the standings to count it", () => {
    expect(seasonOver(races, 1, during)).toBe(false);
    expect(seasonOver(races, 1, after)).toBe(false); // nobody is champion on the standings of the race before
    expect(seasonOver(races, 2, after)).toBe(true);
    expect(seasonOver(races, undefined, after)).toBe(false);
    expect(seasonOver([], undefined, after)).toBe(false);
  });
  it("counts a last race whose sessions aren't known", () => {
    expect(seasonOver([races[0]!, { ...races[1]!, sessions: [] }], 1, after)).toBe(false);
    expect(seasonOver([races[0]!, { ...races[1]!, sessions: [] }], 2, after)).toBe(true);
  });
  it("doesn't wait for a cancelled last race", () => {
    const cancelled = { ...races[1]!, sessions: [{ ...races[1]!.sessions[0]!, status: "cancelled" }] };
    expect(seasonOver([races[0]!, cancelled], 1, after)).toBe(true);
  });
});
