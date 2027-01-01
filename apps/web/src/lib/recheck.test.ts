import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { recheck } from "./recheck";

let hidden = false;
beforeEach(() => {
  hidden = false;
  vi.useFakeTimers();
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
});
afterEach(() => void (vi.useRealTimers(), vi.restoreAllMocks()));
const pass = (s: number) => vi.advanceTimersByTimeAsync(s * 1000);

it("looks less and less often, then gives up", async () => {
  const look = vi.fn(async () => true);
  const gaveUp = vi.fn();
  recheck(look, gaveUp, () => 0);
  const calls: number[] = [];
  for (const s of [34, 1, 69, 1, 139, 1, 279, 1]) { await pass(s); calls.push(look.mock.calls.length); }
  expect(calls).toEqual([0, 1, 1, 2, 2, 3, 3, 4]);
  await pass(36_000);
  expect(look).toHaveBeenCalledTimes(10);
  expect(gaveUp).toHaveBeenCalledTimes(1);
});

it("stops when it is over, or when told to", async () => {
  const over = vi.fn(async () => false);
  recheck(over, undefined, () => 0);
  await pass(1_000);
  expect(over).toHaveBeenCalledTimes(1);
  const look = vi.fn(async () => true);
  const stop = recheck(look, undefined, () => 0);
  await pass(35);
  stop();
  await pass(1_000);
  expect(look).toHaveBeenCalledTimes(1);
});

it("waits while nobody is looking at the page", async () => {
  const look = vi.fn(async () => false);
  hidden = true;
  recheck(look, undefined, () => 0);
  await pass(3_600);
  expect(look).not.toHaveBeenCalled();
  hidden = false;
  document.dispatchEvent(new Event("visibilitychange"));
  expect(look).toHaveBeenCalledTimes(1);
});

it("takes an error for 'still down'", async () => {
  const look = vi.fn(() => Promise.reject(new Error("x")));
  recheck(look, undefined, () => 0);
  await pass(105);
  expect(look).toHaveBeenCalledTimes(2);
});
