import { describe, expect, it } from "vitest";
import { ARRIVE_S, pitPose, STATIONARY_S, STOP_S } from "./pit-stop";

describe("pitPose", () => {
  it("never moves the car while it is lifted or has no wheels", () => {
    for (let t = 0; t <= STOP_S; t += 0.01) {
      const p = pitPose(t);
      if (p.lift > 0 || p.fitted === "none") expect(p.x).toBe(0);
      if (p.fitted === "none") expect(p.lift).toBeGreaterThan(0.05);
    }
  });
  it("arrives on the old tyres and leaves on the new ones", () => {
    expect(pitPose(0)).toMatchObject({ fitted: "old", x: -15 });
    expect(pitPose(ARRIVE_S + STATIONARY_S + 0.01)).toMatchObject({ fitted: "new", lift: 0 });
    expect(pitPose(STOP_S).x).toBeCloseTo(15);
  });
  it("is back on the ground before it goes", () => {
    expect(pitPose(ARRIVE_S + STATIONARY_S - 0.01).lift).toBeCloseTo(0, 5);
  });
  it("moves smoothly", () => {
    for (let t = 0.01; t <= STOP_S; t += 0.01) expect(Math.abs(pitPose(t).x - pitPose(t - 0.01).x)).toBeLessThan(0.15);
  });
});
