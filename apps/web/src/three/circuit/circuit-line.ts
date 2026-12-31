import type { TelemetryCircuit } from "@f1/contract";

/** A place on the circuit in scene coordinates (x east, y up, z south), metres. */
export interface Pose {
  x: number;
  y: number;
  z: number;
  /** Rotation about the vertical that points a car down the road. */
  heading: number;
  /** Uphill angle, radians. */
  slope: number;
}

/**
 * The circuit's reference line as evenly spaced, closed stations. Turns distance along the lap into a place,
 * a direction and a curvature. The API's y is north; the scene's z is south.
 */
export class CircuitLine {
  readonly length: number;
  readonly count: number;
  readonly step: number;
  readonly hasElevation: boolean;
  private readonly curvature: Float64Array;

  constructor(readonly source: TelemetryCircuit) {
    this.count = source.x.length;
    this.length = source.length_m;
    this.step = this.length / this.count;
    this.hasElevation = source.z !== null;
    this.curvature = this.bend();
  }

  station(i: number): { x: number; y: number; z: number } {
    const k = ((i % this.count) + this.count) % this.count;
    return { x: this.source.x[k]!, y: this.source.z?.[k] ?? 0, z: -this.source.y[k]! };
  }

  private bend(): Float64Array {
    const n = this.count;
    const raw = new Float64Array(n);
    const reach = Math.max(1, Math.round(8 / this.step));
    for (let i = 0; i < n; i++) {
      const [a, b, c] = [this.station(i - reach), this.station(i), this.station(i + reach)];
      // Menger curvature: 4 * area / product of the sides, signed positive to the left.
      const cross = (b.x - a.x) * -(c.z - a.z) - -(b.z - a.z) * (c.x - a.x);
      const sides = Math.hypot(b.x - a.x, b.z - a.z) * Math.hypot(c.x - b.x, c.z - b.z) * Math.hypot(c.x - a.x, c.z - a.z);
      raw[i] = sides > 0 ? (2 * cross) / sides : 0;
    }
    return raw;
  }

  private wrap(s: number): number {
    return ((s % this.length) + this.length) % this.length;
  }

  /** 1/m, positive to the left. */
  curvatureAt(s: number): number {
    const f = this.wrap(s) / this.step;
    const i = Math.floor(f);
    const u = f - i;
    return this.curvature[i % this.count]! * (1 - u) + this.curvature[(i + 1) % this.count]! * u;
  }

  /** The road at distance `s`, `left` metres to the left of the line. Catmull-Rom between stations 4 m apart. */
  poseAt(s: number, left = 0, out: Pose = { x: 0, y: 0, z: 0, heading: 0, slope: 0 }): Pose {
    const f = this.wrap(s) / this.step;
    const i = Math.floor(f);
    const u = f - i;
    const [p0, p1, p2, p3] = [this.station(i - 1), this.station(i), this.station(i + 1), this.station(i + 2)];
    const at = (a: number, b: number, c: number, d: number) => b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)));
    const slope = (a: number, b: number, c: number, d: number) => 0.5 * (c - a + 2 * u * (2 * a - 5 * b + 4 * c - d) + 3 * u * u * (3 * (b - c) + d - a));
    const dx = slope(p0.x, p1.x, p2.x, p3.x);
    const dy = slope(p0.y, p1.y, p2.y, p3.y);
    const dz = slope(p0.z, p1.z, p2.z, p3.z);
    const flat = Math.hypot(dx, dz) || 1;
    out.x = at(p0.x, p1.x, p2.x, p3.x) + (dz / flat) * left;
    out.y = at(p0.y, p1.y, p2.y, p3.y);
    out.z = at(p0.z, p1.z, p2.z, p3.z) - (dx / flat) * left;
    out.heading = Math.atan2(-dz, dx);
    out.slope = Math.atan2(dy, flat);
    return out;
  }
}
