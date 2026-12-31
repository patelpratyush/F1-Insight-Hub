import { BoxGeometry, Group, InstancedMesh, Mesh, MeshBasicMaterial } from "three";
import { afterEach, describe, expect, it } from "vitest";
import { countCars, estimateMemory, FrameStats, perfWanted } from "./diagnostics";
import { FramePace } from "./frame-pace";

describe("FrameStats", () => {
  it("averages over time, not over frames, and finds the slowest hundredth", () => {
    const s = new FrameStats();
    expect(s.read()).toBeNull();
    for (let i = 0; i < 198; i++) s.add(10);
    s.add(100);
    s.add(100);
    const r = s.read()!;
    expect(r.average_fps).toBeCloseTo((1000 * 200) / 2180);
    expect(r.low_1pct_fps).toBeCloseTo(10);
    expect(r.frame_ms).toMatchObject({ median: 10, worst: 100 });
    expect(r.distribution).toEqual([0, 0.99, 0, 0, 0, 0.01, 0]);
  });
  it("keeps only the latest frames", () => {
    const s = new FrameStats(10);
    for (let i = 0; i < 100; i++) s.add(50);
    for (let i = 0; i < 10; i++) s.add(5);
    expect(s.read()).toMatchObject({ frames: 10, average_fps: 200 });
    s.clear();
    expect(s.read()).toBeNull();
  });
});

describe("FramePace", () => {
  const browser = () => {
    let now = 0;
    let queue: ((t: number) => void)[] = [];
    const pace = new FramePace(() => now, (cb) => queue.push(cb));
    /** One browser frame; `order` says whether the scene draws before or after our own callback runs. */
    const tick = (ms: number, draws: boolean, order: "before" | "after" = "after") => {
      now += ms;
      const due = queue;
      queue = [];
      const first = draws && order === "before" ? pace.frame() : null;
      due.forEach((cb) => cb(now));
      return draws && order === "after" ? pace.frame() : first;
    };
    return tick;
  };
  it.each(["before", "after"] as const)("times neighbouring frames when the scene draws %s us", (order) => {
    const tick = browser();
    expect(tick(16, true, order)).toBeNull();
    expect(tick(16, true, order)).toBe(16);
    expect(tick(40, true, order)).toBe(40);
  });
  it("doesn't take a pause for a slow frame", () => {
    const tick = browser();
    tick(16, true);
    tick(16, true);
    tick(16, false);
    tick(16, false);
    expect(tick(16, true)).toBeNull();
    expect(tick(16, true)).toBe(16);
  });
});

it("counts cars and shared memory once", () => {
  const scene = new Group();
  const shared = new BoxGeometry();
  const car = () => {
    const g = new Group();
    g.userData.cars = { count: 1, detail: "low" };
    g.add(new Mesh(shared, new MeshBasicMaterial()));
    return g;
  };
  scene.add(car(), car());
  const one = estimateMemory(scene.children[0]!);
  expect(one).toBeGreaterThan(0);
  expect(estimateMemory(scene)).toBe(one);
  const field = new InstancedMesh(shared, new MeshBasicMaterial(), 20);
  field.userData.cars = { count: 20, detail: "grid" };
  scene.add(field);
  expect(countCars(scene)).toEqual({ count: 22, detail: { low: 2, grid: 20 } });
});

describe("the performance panel", () => {
  afterEach(() => {
    sessionStorage.clear();
    history.replaceState(null, "", "/");
  });
  it("is off unless asked for, and stays on in the same tab", () => {
    expect(perfWanted()).toBe(false);
    history.replaceState(null, "", "/garage?perf=1");
    expect(perfWanted()).toBe(true);
    history.replaceState(null, "", "/replay");
    expect(perfWanted()).toBe(true);
    history.replaceState(null, "", "/replay?perf=0");
    expect(perfWanted()).toBe(false);
  });
});
