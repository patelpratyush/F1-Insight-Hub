import { beforeEach, describe, expect, it, vi } from "vitest";
import { type DeviceHints, FrameWatch, guessTier, nextTierDown, readChoice, subscribeChoice, writeChoice } from "./quality";

const device = (d: Partial<DeviceHints>): DeviceHints => ({ renderer: "NVIDIA GeForce", cores: 12, memoryGb: 16, coarsePointer: false, smallestSide: 1080, ...d });

describe("guessTier", () => {
  it.each([
    ["high", {}],
    ["low", { renderer: "Google SwiftShader" }],
    ["medium", { renderer: "Intel(R) UHD Graphics 620" }],
    ["high", { renderer: "Intel(R) Arc(TM) A770" }],
    ["medium", { coarsePointer: true, smallestSide: 390, cores: 8, memoryGb: null }],
    ["low", { coarsePointer: true, smallestSide: 390, cores: 4 }],
    ["low", { cores: 2 }],
  ] as const)("picks %s for %o", (tier, d) => expect(guessTier(device(d))).toBe(tier));
  it("steps down to low and stops there", () => {
    expect([nextTierDown("ultra"), nextTierDown("medium"), nextTierDown("low")]).toEqual(["high", "low", "low"]);
  });
});

describe("FrameWatch", () => {
  const feed = (w: FrameWatch, dt: number, n: number) => Array.from({ length: n }, () => w.sample(dt)).filter(Boolean).length;
  it("ignores the first frames, a smooth run and one long hitch", () => {
    const w = new FrameWatch();
    expect(feed(w, 200, 30)).toBe(0);
    expect(feed(w, 16, 200)).toBe(0);
    expect(w.sample(5000)).toBe(false);
  });
  it("speaks up once for a sustained slump, then gives the change time to help", () => {
    const w = new FrameWatch();
    feed(w, 16, 30);
    expect(feed(w, 60, 45)).toBe(1);
    expect(feed(w, 60, 30)).toBe(0);
  });
});

describe("the reader's own choice", () => {
  beforeEach(() => localStorage.clear());
  it("is remembered, announced and can go back to automatic", () => {
    const heard = vi.fn();
    const stop = subscribeChoice(heard);
    writeChoice("ultra");
    expect(readChoice()).toBe("ultra");
    writeChoice("auto");
    expect(readChoice()).toBe("auto");
    expect(heard).toHaveBeenCalledTimes(2);
    stop();
  });
  it("ignores a stored value that means nothing", () => {
    localStorage.setItem("f1:3d-quality", "extreme");
    expect(readChoice()).toBe("auto");
  });
});
