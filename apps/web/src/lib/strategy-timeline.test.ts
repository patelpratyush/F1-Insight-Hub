import { describe, expect, it } from "vitest";
import type { components } from "@f1/contract";
import { compoundAt, gapTo, nextStop, realStrategies } from "./strategy-timeline";

type RaceStrategy = components["schemas"]["RaceStrategy"];
const line = (...cumulative_s: number[]) => ({ name: "", cumulative_s, lap_time_s: [], tyre_age: [], stops: [] });

describe("strategy timeline", () => {
  it("changes tyres on the lap after the stop", () => {
    const stints = [{ compound: "SOFT" as const, laps: 10 }, { compound: "HARD" as const, laps: 20 }];
    expect([1, 10, 11, 30, 99].map((l) => compoundAt(stints, l))).toEqual(["SOFT", "SOFT", "HARD", "HARD", "HARD"]);
  });
  it("counts the gap as seconds behind", () => {
    expect(gapTo(line(90, 185), line(91, 180))).toEqual([-1, 5]);
  });
  it("finds the stop still to come", () => {
    expect(nextStop([{ lap: 10 }, { lap: 30 }], 11)?.lap).toBe(30);
    expect(nextStop([{ lap: 10 }], 11)).toBeUndefined();
  });
  it("only offers real strategies that cover the race on known tyres", () => {
    const driver = (family_name: string) => ({ id: family_name, ref: family_name, code: null, given_name: "", family_name, number: null });
    const stint = (n: number, compound: string, laps: number) => ({ n, compound, laps, lap_start: 1, lap_end: laps });
    const race = {
      total_laps: 50,
      drivers: [
        { driver: driver("Full"), pit_stops: [], stints: [stint(1, "SOFT", 20), stint(2, "HARD", 30)] },
        { driver: driver("Retired"), pit_stops: [], stints: [stint(1, "SOFT", 20)] },
        { driver: driver("Unknown"), pit_stops: [], stints: [stint(1, "UNKNOWN", 20), stint(2, "HARD", 30)] },
      ],
    } as RaceStrategy;
    expect(realStrategies(race)).toEqual([{ driver: "Full", strategy: { name: "Full's race", stints: [{ compound: "SOFT", laps: 20 }, { compound: "HARD", laps: 30 }] } }]);
  });
});
