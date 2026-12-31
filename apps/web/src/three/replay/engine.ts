import type { CircuitLine, Pose } from "../circuit/circuit-line";
import { restingState, type CarState } from "../types";
import { partnerTime, type Reading, type ReplayLap, type SyncMode } from "./lap-data";

/** apart: side by side so both can be seen. line: both on the shared line. measured: the feed's own sideways offset. */
export type Spacing = "apart" | "line" | "measured";
export type CarId = "a" | "b";

const LANE_M = 1.45;
const EDGE_M = 5;

/** One car in the scene: where it is, what it is doing, and which lap that comes from. */
export interface Runner {
  readonly lap: ReplayLap;
  readonly state: CarState;
  readonly pose: Pose;
  /** Seconds into its own lap. Differs from the clock only when cars are lined up by distance. */
  t: number;
  reading: Reading;
  left: number;
}

const runner = (lap: ReplayLap): Runner => ({
  lap, state: restingState(), pose: { x: 0, y: 0, z: 0, heading: 0, slope: 0 }, t: 0, reading: lap.read(0), left: 0,
});

/** Works out both cars for a moment on the clock. Holds no time of its own: the same input gives the same picture. */
export class ReplayEngine {
  readonly a: Runner;
  readonly b: Runner | null;

  constructor(readonly line: CircuitLine, a: ReplayLap, b: ReplayLap | null) {
    this.a = runner(a);
    this.b = b ? runner(b) : null;
  }

  update(seconds: number, sync: SyncMode, spacing: Spacing): void {
    this.place(this.a, seconds, spacing, LANE_M);
    if (this.b) this.place(this.b, partnerTime(sync, this.a.lap, this.b.lap, seconds), spacing, -LANE_M);
  }

  private place(r: Runner, t: number, spacing: Spacing, lane: number) {
    r.t = t;
    r.reading = r.lap.pose(t, this.line, r.state);
    r.left = spacing === "measured" ? Math.max(-EDGE_M, Math.min(EDGE_M, r.reading.lateral_m)) : spacing === "apart" && this.b ? lane : 0;
    this.line.poseAt(r.reading.progress_m, r.left, r.pose);
  }
}
