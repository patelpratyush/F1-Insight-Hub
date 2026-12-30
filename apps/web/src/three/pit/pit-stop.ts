/** The choreography of one stop. Illustrative: nothing here is measured, only the total pit loss is an input. */

export const ARRIVE_S = 2.4;
/** A quick but ordinary modern stop. Shown to separate standing still from driving through the pit lane. */
export const STATIONARY_S = 2.5;
export const LEAVE_S = 2.2;
export const STOP_S = ARRIVE_S + STATIONARY_S + LEAVE_S;

export interface PitPose {
  /** Metres from the box, along the car. */
  x: number;
  /** Metres the wheels have rolled. */
  rolled: number;
  lift: number;
  /** 0 fitted, 1 clear of the car. */
  oldWheel: number;
  newWheel: number;
  /** Which set is on the car. */
  fitted: "old" | "none" | "new";
  /** 0 away from the hubs, 1 on them. */
  guns: number;
  phase: "Arriving" | "Lifting" | "Old tyres off" | "New tyres on" | "Lowering" | "Leaving";
}

const RUN_M = 15;
const LIFT_M = 0.085;
const smooth = (t: number) => {
  const k = Math.min(1, Math.max(0, t));
  return k * k * (3 - 2 * k);
};
const part = (t: number, from: number, to: number) => (t - from) / (to - from);

export function pitPose(at_s: number): PitPose {
  const t = Math.min(STOP_S, Math.max(0, at_s));
  if (t < ARRIVE_S) {
    const k = 1 - t / ARRIVE_S;
    const x = -RUN_M * k * k; // braking evenly to a halt
    return { x, rolled: x, lift: 0, oldWheel: 0, newWheel: 1, fitted: "old", guns: 0, phase: "Arriving" };
  }
  const s = t - ARRIVE_S;
  if (s < STATIONARY_S) {
    const lift = LIFT_M * (smooth(part(s, 0.05, 0.4)) - smooth(part(s, 2.05, 2.35)));
    const oldWheel = smooth(part(s, 0.55, 1.15));
    const newWheel = 1 - smooth(part(s, 1.05, 1.65));
    const guns = smooth(part(s, 0.1, 0.35)) - smooth(part(s, 0.55, 0.75)) + smooth(part(s, 1.5, 1.7)) - smooth(part(s, 2.0, 2.2));
    return {
      x: 0, rolled: 0, lift, oldWheel, newWheel, guns,
      fitted: oldWheel <= 0 ? "old" : newWheel <= 0 ? "new" : "none",
      phase: s < 0.5 ? "Lifting" : s < 1.1 ? "Old tyres off" : s < 2 ? "New tyres on" : "Lowering",
    };
  }
  const k = (s - STATIONARY_S) / LEAVE_S;
  const x = RUN_M * k * k;
  return { x, rolled: x, lift: 0, oldWheel: 1, newWheel: 0, fitted: "new", guns: 0, phase: "Leaving" };
}
