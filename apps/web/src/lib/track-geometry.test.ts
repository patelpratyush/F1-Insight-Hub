import { describe, expect, it } from "vitest";
import { indexAtValue, normalizeTrack, pointAt, resample, valueAt } from "./track-geometry";

describe("normalizeTrack", () => {
  it("fits into the square preserving aspect ratio and flips Y", () => {
    // 200 wide, 100 tall: scale = (100 - 2*10) / 200 = 0.4, centred vertically.
    const { points } = normalizeTrack([0, 200, 200], [0, 0, 100], 100, 10);
    expect(points[0]).toEqual([10, 70]); // bottom of the data is lower on screen
    expect(points[1]).toEqual([90, 70]);
    expect(points[2]).toEqual([90, 30]);
    const width = points[1]![0] - points[0]![0];
    const height = points[1]![1] - points[2]![1];
    expect(width / height).toBeCloseTo(2);
  });

  it("returns an empty path for empty and single-point input", () => {
    expect(normalizeTrack([], [], 100, 10)).toEqual({ points: [], path: "" });
    expect(normalizeTrack([5], [5], 100, 10).path).toBe("");
  });

  it("does not divide by zero on a zero-width track", () => {
    const { points, path } = normalizeTrack([3, 3, 3], [0, 50, 100], 100, 10);
    for (const [px, py] of points) {
      expect(Number.isFinite(px)).toBe(true);
      expect(Number.isFinite(py)).toBe(true);
    }
    expect(points[0]![0]).toBe(50); // centred horizontally
    expect(path.startsWith("M")).toBe(true);
    expect(path).not.toContain("NaN");
  });

  it("builds an SVG path through every point", () => {
    expect(normalizeTrack([0, 1], [0, 1], 10, 0).path).toBe("M0,10L10,0");
  });
});

describe("pointAt", () => {
  const pts: [number, number][] = [[0, 0], [10, 0], [10, 10]];
  it("interpolates fractional indices and clamps to the ends", () => {
    expect(pointAt(pts, 1)).toEqual([10, 0]);
    expect(pointAt(pts, 0.5)).toEqual([5, 0]);
    expect(pointAt(pts, -3)).toEqual([0, 0]);
    expect(pointAt(pts, 9)).toEqual([10, 10]);
    expect(pointAt([], 0)).toBeNull();
  });
});

describe("resample", () => {
  it("stretches an array to n points by fraction of its length", () => {
    expect(resample([0, 10], 3)).toEqual([0, 5, 10]);
    expect(resample([0, 1, 2, 3, 4], 3)).toEqual([0, 2, 4]);
    expect(resample([7], 3)).toEqual([7, 7, 7]);
    expect(resample([], 3)).toEqual([]);
  });
});

describe("indexAtValue / valueAt", () => {
  const time = [0, 1, 2, 2, 4];
  it("finds the fractional index where a lap reaches a time", () => {
    expect(indexAtValue(time, 0.5)).toBe(0.5);
    expect(indexAtValue(time, 3)).toBe(3.5);
    expect(indexAtValue(time, -1)).toBe(0);
    expect(indexAtValue(time, 99)).toBe(4);
    expect(indexAtValue([], 1)).toBe(0);
  });
  it("reads a series at a fractional index", () => {
    expect(valueAt(time, 3.5)).toBe(3);
    expect(valueAt(time, 10)).toBe(4);
    expect(valueAt([], 1)).toBe(0);
  });
});
