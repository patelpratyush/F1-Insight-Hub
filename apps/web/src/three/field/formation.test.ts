import { describe, expect, it } from "vitest";
import { between, slotAt } from "./formation";

describe("between", () => {
  it("starts and ends exactly in the slots", () => {
    expect(between(4, 9, 0)).toMatchObject(slotAt(4));
    expect(between(4, 9, 1)).toMatchObject(slotAt(9));
  });
  it("leaves a car that keeps its place alone", () => {
    for (const t of [0, 0.3, 0.8]) expect(between(5, 5, t)).toMatchObject(slotAt(5));
  });
  it("moves cars going forwards and backwards on opposite sides, clear of the standing cars", () => {
    for (const t of [0.35, 0.5, 0.65]) {
      expect(between(8, 2, t).z).toBeLessThan(slotAt(0).z - 2);
      expect(between(2, 8, t).z).toBeGreaterThan(slotAt(1).z + 2);
    }
  });
  it("never jumps", () => {
    let last = between(20, 1, 0);
    for (let t = 0.01; t <= 1.0001; t += 0.01) {
      const now = between(20, 1, t);
      expect(Math.hypot(now.x - last.x, now.z - last.z)).toBeLessThan(2.2);
      last = now;
    }
  });
});
