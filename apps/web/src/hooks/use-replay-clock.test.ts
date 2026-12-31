import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { REPLAY_SPEEDS, useReplayClock } from "./use-replay-clock";

// Fake rAF: frames run only when the test calls frame(timestamp).
let queue = new Map<number, FrameRequestCallback>();
let nextId = 1;
const cancel = vi.fn((id: number) => queue.delete(id));

function frame(ts: number) {
  const pending = [...queue.values()];
  queue = new Map();
  act(() => pending.forEach((cb) => cb(ts)));
}

beforeEach(() => {
  queue = new Map();
  nextId = 1;
  cancel.mockClear();
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
    const id = nextId++;
    queue.set(id, cb);
    return id;
  });
  vi.stubGlobal("cancelAnimationFrame", cancel);
});

afterEach(() => vi.unstubAllGlobals());

describe("useReplayClock", () => {
  it("advances with rAF at the chosen speed", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 10_000, speed: 2, startPaused: false }));
    expect(result.current.playing).toBe(true);
    frame(1000); // first frame only records the timestamp
    frame(1500);
    expect(result.current.t).toBe(1000);
    expect(REPLAY_SPEEDS).toEqual([0.1, 0.25, 0.5, 1, 1.5, 2, 4]);
  });

  it("stays paused when asked to start paused", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 10_000, speed: 1, startPaused: true }));
    expect(result.current.playing).toBe(false);
    frame(0);
    frame(500);
    expect(result.current.t).toBe(0);
    act(() => result.current.play());
    frame(1000);
    frame(1250);
    expect(result.current.t).toBe(250);
  });

  it("clamps at the end and stops", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 1000, speed: 1, startPaused: false }));
    frame(0);
    frame(5000);
    expect(result.current.t).toBe(1000);
    expect(result.current.playing).toBe(false);
    expect(queue.size).toBe(0);
  });

  it("seek clamps below 0 and above the duration", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 1000, speed: 1, startPaused: true }));
    act(() => result.current.seek(-500));
    expect(result.current.t).toBe(0);
    act(() => result.current.seek(5000));
    expect(result.current.t).toBe(1000);
  });

  it("speed change preserves position", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 10_000, speed: 1, startPaused: false }));
    frame(0);
    frame(400);
    expect(result.current.t).toBe(400);
    act(() => result.current.setSpeed(4));
    expect(result.current.t).toBe(400);
    expect(result.current.speed).toBe(4);
    frame(1000);
    frame(1100);
    expect(result.current.t).toBe(800);
  });

  it("play at the end restarts from zero", () => {
    const { result } = renderHook(() => useReplayClock({ durationMs: 1000, speed: 1, startPaused: true }));
    act(() => result.current.seek(1000));
    act(() => result.current.play());
    expect(result.current.t).toBe(0);
    expect(result.current.playing).toBe(true);
  });

  it("unmount cancels rAF", () => {
    const { unmount } = renderHook(() => useReplayClock({ durationMs: 10_000, speed: 1, startPaused: false }));
    frame(0);
    unmount();
    expect(cancel).toHaveBeenCalled();
    expect(queue.size).toBe(0);
  });
});
