import { describe, expect, it } from "vitest";
import { moveBoundary, validateStrategyForm, type StrategyValue } from "./strategy-form";

type C = StrategyValue["stints"][number]["compound"];
const s = (...stints: [C, number][]): StrategyValue => ({
  name: "Plan",
  stints: stints.map(([compound, laps]) => ({ compound, laps })),
});
const form = (...strategies: StrategyValue[]) => ({ strategies, n: 5000 });

describe("validateStrategyForm (mirrors the api rules)", () => {
  it("accepts a legal one-stop and two-stop dry race", () => {
    const errors = validateStrategyForm(form(s(["MEDIUM", 25], ["HARD", 32]), s(["SOFT", 15], ["MEDIUM", 20], ["HARD", 22])), 57, false);
    expect(errors).toEqual({ strategies: {} });
  });

  it("EMPTY_STINT: a zero-lap stint", () => {
    expect(validateStrategyForm(form(s(["SOFT", 0], ["HARD", 57])), 57, false).strategies[0]).toEqual({
      code: "EMPTY_STINT",
      message: "Stint 1 must be at least one lap (no pit stop on lap 0 or on the last lap).",
    });
  });

  it("TOO_MANY_STOPS: more than 5 stops", () => {
    const seven = s(["SOFT", 8], ["HARD", 8], ["SOFT", 8], ["HARD", 8], ["SOFT", 8], ["HARD", 8], ["SOFT", 9]);
    expect(validateStrategyForm(form(seven), 57, false).strategies[0]).toEqual({
      code: "TOO_MANY_STOPS",
      message: "6 pit stops; at most 5 allowed.",
    });
  });

  it("LAP_COUNT_MISMATCH: stints do not cover the race", () => {
    expect(validateStrategyForm(form(s(["SOFT", 20], ["HARD", 30])), 57, false).strategies[0]).toEqual({
      code: "LAP_COUNT_MISMATCH",
      message: "Stints cover 50 laps but the race is 57 laps.",
    });
  });

  it("NEEDS_TWO_COMPOUNDS: dry race on one dry compound, but fine when wet", () => {
    const single = s(["HARD", 30], ["HARD", 27]);
    expect(validateStrategyForm(form(single), 57, false).strategies[0]?.code).toBe("NEEDS_TWO_COMPOUNDS");
    expect(validateStrategyForm(form(single), 57, true).strategies[0]).toBeUndefined();
    // Wet-weather tyres don't count toward the two dry compounds.
    expect(validateStrategyForm(form(s(["INTERMEDIATE", 20], ["SOFT", 37])), 57, false).strategies[0]?.code).toBe(
      "NEEDS_TWO_COMPOUNDS",
    );
  });

  it("TOO_MANY_SIMULATIONS: n x strategies over 60,000", () => {
    const ok = s(["MEDIUM", 25], ["HARD", 32]);
    expect(validateStrategyForm({ strategies: [ok, ok, ok, ok], n: 20000 }, 57, false).form).toEqual({
      code: "TOO_MANY_SIMULATIONS",
      message: "80000 simulations requested; at most 60000 (n x strategies).",
    });
    expect(validateStrategyForm({ strategies: [ok, ok, ok], n: 20000 }, 57, false).form).toBeUndefined();
  });

  it("reports the first failing rule per strategy, by index, in the api's order", () => {
    const errors = validateStrategyForm(form(s(["MEDIUM", 25], ["HARD", 32]), s(["SOFT", 0], ["SOFT", 10])), 57, false);
    expect(Object.keys(errors.strategies)).toEqual(["1"]);
    expect(errors.strategies[1]?.code).toBe("EMPTY_STINT");
  });

  it("checks the name and race length bounds of the api schema", () => {
    expect(validateStrategyForm(form({ ...s(["MEDIUM", 25], ["HARD", 32]), name: " " }), 57, false).strategies[0]?.code).toBe(
      "INVALID_NAME",
    );
    expect(validateStrategyForm(form(s(["MEDIUM", 10], ["HARD", 9])), 19, false).form?.code).toBe("INVALID_TOTAL_LAPS");
  });
});

describe("moveBoundary", () => {
  const stints = [
    { compound: "MEDIUM" as const, laps: 2 },
    { compound: "HARD" as const, laps: 3 },
  ];
  it("moves a pit stop by laps, keeping the total", () => {
    expect(moveBoundary(stints, 0, 1).map((x) => x.laps)).toEqual([3, 2]);
    expect(moveBoundary(stints, 0, -1).map((x) => x.laps)).toEqual([1, 4]);
  });
  it("never makes a stint zero laps", () => {
    expect(moveBoundary(stints, 0, -5).map((x) => x.laps)).toEqual([1, 4]);
    expect(moveBoundary(stints, 0, 9).map((x) => x.laps)).toEqual([4, 1]);
  });
});
