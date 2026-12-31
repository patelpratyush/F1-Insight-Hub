import type { components } from "@f1/contract";
import { describe, expect, it } from "vitest";
import { actualOrder, predictedOrder, sampleOrder, samplingError, startingOrder, tally, type Order, type Simulation } from "./prediction-order";

type Row = components["schemas"]["DriverPredictionOut"];
type Result = components["schemas"]["ResultRow"];
const driver = (ref: string) => ({ id: ref, ref, code: ref.toUpperCase(), given_name: "", family_name: ref, number: 1 });
const row = (ref: string, grid: number, expected: number, win = 0.1): Row => ({
  driver: driver(ref), team_ref: "t", grid, win_prob: win, podium_prob: 0, points_prob: 0, expected_position: expected, position_ci95: [1, 3], dnf_prob: 0.1,
});
const rows = [row("a", 3, 1.5), row("b", 1, 2.2), row("c", 2, 2.2, 0.4)];
const result = (ref: string, position: number | null) => ({ driver: driver(ref), position }) as Result;
const line = (o: Order) => [...o].sort((x, y) => x[1].slot - y[1].slot).map(([ref, p]) => `${ref}${p.out ? "x" : ""}${p.change ?? ""}`);

const sim: Simulation = {
  run_id: "r", kind: "published", model_version: "1", n: 100, seed: 1, rain_probability: 0, safety_car_rate: 0.5, reproduced: true,
  drivers: ["b", "c", "a"],
  checkpoints: [
    { n: 10, finishes: [[5, 2, 1], [2, 5, 3], [3, 2, 3]], retirements: [2, 0, 2] },
    { n: 100, finishes: [[40, 30, 20], [30, 40, 20], [30, 20, 40]], retirements: [10, 10, 10] },
  ],
  samples: [{ order: [2, 1, 0], retired: [0] }],
};

describe("orders on the 3D grid", () => {
  it("starts from the grid the simulation used", () => {
    expect(line(startingOrder(rows))).toEqual(["b", "c", "a"]);
  });
  it("ranks the prediction by average finish, then by win chance", () => {
    expect(line(predictedOrder(rows))).toEqual(["a2", "c0", "b-2"]);
  });
  it("puts cars that didn't finish at the back and gives them no change", () => {
    expect(line(actualOrder(rows, [result("a", null), result("c", 1), result("b", 2)])!)).toEqual(["c1", "b-1", "ax"]);
  });
  it("keeps a predicted driver who never raced, and drops a stand-in the model didn't know", () => {
    expect(line(actualOrder(rows, [result("z", 1), result("c", 2), result("b", 3)])!)).toEqual(["c1", "b-1", "ax"]);
  });
  it("has no actual order before the race", () => {
    expect(actualOrder(rows, [])).toBeNull();
  });
  it("shows a simulated race exactly as drawn", () => {
    expect(line(sampleOrder(rows, sim, 0)!)).toEqual(["a2", "c0", "bx"]);
    expect(sampleOrder(rows, sim, 5)).toBeNull();
  });
});

describe("tally", () => {
  it("turns counts into shares that cover every race", () => {
    const t = tally(sim, "b", 1)!;
    expect(t.win).toBe(0.4);
    expect(t.finishes.reduce((x, y) => x + y, 0) + t.retired).toBeCloseTo(1);
    expect(tally(sim, "nobody", 1)).toBeNull();
  });
  it("shrinks the sampling error with the square root of the races", () => {
    expect(samplingError(0.5, 100)).toBeCloseTo(0.098, 3);
    expect(samplingError(0.5, 10_000)).toBeCloseTo(0.0098, 4);
    expect(samplingError(0, 100)).toBe(0);
  });
});
