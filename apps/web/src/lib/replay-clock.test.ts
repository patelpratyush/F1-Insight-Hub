import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ReplayClock } from "./replay-clock";

let next: FrameRequestCallback | null = null;
const frame = (ts: number) => {
  const cb = next;
  next = null;
  cb?.(ts);
};
beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => ((next = cb), 1));
  vi.stubGlobal("cancelAnimationFrame", () => (next = null));
});
afterEach(() => vi.unstubAllGlobals());

describe("ReplayClock", () => {
  const loop = { start: 1000, end: 2000, label: "Sector 1" };
  it("repeats a stretch without running past its end", () => {
    const clock = new ReplayClock(5000);
    clock.setLoop(loop);
    expect(clock.t).toBe(1000); // jumps in when outside it
    clock.play();
    frame(0);
    frame(900);
    expect(clock.t).toBe(1900);
    frame(1100);
    expect(clock.t).toBe(1000);
    clock.setLoop(null);
    frame(5000);
    expect(clock.t).toBe(4900);
  });
  it("tells frame listeners about seeks and status listeners only about controls", () => {
    const clock = new ReplayClock(5000);
    const [onFrame, onStatus] = [vi.fn(), vi.fn()];
    clock.subscribeFrame(onFrame);
    const stop = clock.subscribe(onStatus);
    clock.seek(700);
    expect(onFrame).toHaveBeenCalledWith(700);
    expect(onStatus).not.toHaveBeenCalled();
    clock.toggle();
    expect(onStatus).toHaveBeenCalledTimes(1);
    stop();
    clock.toggle();
    expect(onStatus).toHaveBeenCalledTimes(1);
  });
  it("starts from the loop when played from outside it, and can't play nothing", () => {
    const clock = new ReplayClock(5000);
    clock.setLoop(loop);
    clock.seek(4000);
    clock.play();
    expect(clock.t).toBe(1000);
    const empty = new ReplayClock(0);
    empty.play();
    expect(empty.status.playing).toBe(false);
  });
});
