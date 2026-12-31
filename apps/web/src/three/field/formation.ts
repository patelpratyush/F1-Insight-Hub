/** Where cars stand. Plain numbers, so the layout and its animation can be tested without a canvas. */

/** Metres between one slot and the next, half the real spacing so a full field fits the view. */
export const SLOT_STEP_M = 4;
export const LANE_M = 1.9;

export interface Placing {
  /** 0 is the front. */
  slot: number;
  /** Out of the race: parked at the back, unlit. */
  out: boolean;
}

export const slotAt = (slot: number): { x: number; z: number } => ({ x: -slot * SLOT_STEP_M, z: slot % 2 === 0 ? -LANE_M : LANE_M });
export const fieldLength = (cars: number): number => Math.max(0, cars - 1) * SLOT_STEP_M;

/** Smooth start and stop. */
export const ease = (t: number): number => (t <= 0 ? 0 : t >= 1 ? 1 : t * t * (3 - 2 * t));

/**
 * One car's place part-way through a change of order. Cars going forwards pull out to the left and cars
 * falling back to the right, so nobody drives through anybody else in the middle of the grid.
 */
export function between(from: number, to: number, t: number): { x: number; z: number; yaw: number } {
  const a = slotAt(from);
  const b = slotAt(to);
  if (from === to || t >= 1) return { ...b, yaw: 0 };
  const k = ease(t);
  const lane = to < from ? -1 : 1;
  const out = Math.min(1, ease(Math.min(t, 1 - t) / 0.28));
  const base = a.z + (b.z - a.z) * k;
  const aside = lane * (LANE_M + 2.9);
  // The nose follows the direction of the lane change only; cars falling back never turn round.
  return { x: a.x + (b.x - a.x) * k, z: base + (aside - base) * out, yaw: 0 };
}
