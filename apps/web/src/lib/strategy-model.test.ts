import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import golden from "./strategy-model.golden.json";
import { localSimulation, localTimeline, type StrategyModel } from "./strategy-model";
import type { Compound } from "./strategy-form";

const model = JSON.parse(readFileSync("public/saved/strategy-model.json", "utf8")) as StrategyModel;

describe.each(golden)("the browser's strategy model, $circuit", (g) => {
  const inputs = {
    season: null, round: null, total_laps: g.laps, pit_loss_s: 22.5, safety_car_probability: 0.4, wet: g.wet, tyre_wear: g.wear, fuel_effect_s: g.fuel,
    strategies: g.plans.map((p, i) => ({ name: `Plan ${i + 1}`, stints: p.map(([compound, laps]) => ({ compound: compound as Compound, laps: laps as number })) })),
  };

  it("times every lap as the service does", () => {
    const { strategies } = localTimeline(model, g.circuit, { ...inputs, safety_car_lap: g.sc_lap });
    strategies.forEach((s, i) => {
      const want = g.timelines[i]!;
      expect(s.tyre_age).toEqual(want.tyre_age);
      expect(s.stops).toEqual(want.stops);
      s.cumulative_s.forEach((t, lap) => expect(t).toBeCloseTo(want.cumulative_s[lap]!, 4));
    });
  });

  it("simulates the same race within the simulation's own error", () => {
    const n = 20_000;
    const result = localSimulation(model, g.circuit, { ...inputs, n, seed: 7 });
    expect(result.verdict).toBe(g.verdict);
    // Which of two equivalent plans comes first is luck.
    if (g.verdict === "faster") expect(result.comparisons.map((c) => c.index)).toEqual(g.simulated.map((c) => c.index));
    result.comparisons.forEach((c) => {
      const want = g.simulated.find((x) => x.index === c.index)!;
      const spread = (want.p90_s - want.p10_s) / 2.56;
      expect(Math.abs(c.mean_time_s - want.mean_time_s)).toBeLessThan((6 * spread) / Math.sqrt(n));
      expect(Math.abs(c.p10_s - want.p10_s)).toBeLessThan(0.05 * spread + 0.05);
      expect(Math.abs(c.p90_s - want.p90_s)).toBeLessThan(0.05 * spread + 0.05);
      expect(Math.abs(c.win_prob_vs_best - want.win_prob_vs_best)).toBeLessThan(0.02);
      expect(c.equivalent_to_best).toBe(want.equivalent_to_best);
    });
  });
});

it("shares a dead heat and says there is nothing between equal plans", () => {
  const plan = { name: "A", stints: [{ compound: "MEDIUM" as const, laps: 25 }, { compound: "HARD" as const, laps: 32 }] };
  const base = { season: null, round: null, total_laps: 57, pit_loss_s: 22, safety_car_probability: 0.3, wet: false, tyre_wear: 1, fuel_effect_s: 0.03, n: 500, seed: null };
  const tie = localSimulation(model, null, { ...base, strategies: [plan, { ...plan, name: "B" }] });
  expect(tie.verdict).toBe("equivalent");
  expect(tie.comparisons.map((c) => c.win_prob_vs_best)).toEqual([0.5, 0.5]);
  expect(localSimulation(model, null, { ...base, strategies: [plan] }).verdict).toBe("insufficient_data");
});
