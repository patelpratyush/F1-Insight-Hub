import { PerspectiveCamera, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { TYRE_RADIUS_M, WHEELBASE_M } from "../car/dimensions";
import { CAMERA_MODES } from "../cameras/modes";
import { CameraRig, tracksidePosts } from "../cameras/rig";
import { barrierMesh, cityBlocks, groundMesh, HALF_ROAD_M, kerbMesh, layOut, roadMesh, vergeMesh } from "../circuit/circuit-geometry";
import { CircuitLine } from "../circuit/circuit-line";
import { restingState } from "../types";
import { ReplayEngine } from "./engine";
import { oval, OVAL_M, steadyLap } from "./fixtures";
import { monotoneAt, monotoneSlopes, partnerTime, positionGap, ReplayLap } from "./lap-data";
import { stripPaint } from "./paint";

const lap = (seconds: number) => {
  const { channels, path } = steadyLap(seconds);
  return new ReplayLap(channels, path, "SOFT");
};

describe("monotone interpolation", () => {
  const x = [0, 1, 2, 3, 4];
  it("passes through every sample and never overshoots or goes backwards", () => {
    const y = [0, 0, 5, 5.1, 20];
    const m = monotoneSlopes(x, y);
    x.forEach((v, i) => expect(monotoneAt(x, y, m, v)).toBeCloseTo(y[i]!, 9));
    let last = -1;
    for (let v = 0; v <= 4; v += 0.01) {
      const now = monotoneAt(x, y, m, v);
      expect(now).toBeGreaterThanOrEqual(last - 1e-9);
      expect(now).toBeLessThanOrEqual(20);
      last = now;
    }
    expect(monotoneAt(x, y, m, 0.5)).toBe(0); // a stopped car stays put
  });
  it("clamps outside the samples and survives an empty lap", () => {
    const m = monotoneSlopes(x, x);
    expect(monotoneAt(x, x, m, -3)).toBe(0);
    expect(monotoneAt(x, x, m, 9)).toBe(4);
    expect(monotoneAt([], [], monotoneSlopes([], []), 1)).toBe(0);
  });
});

describe("CircuitLine", () => {
  const line = new CircuitLine(oval((s) => 5 * Math.sin((s / OVAL_M) * 2 * Math.PI)));
  it("puts north at -z and heads the car along the road", () => {
    const p = line.poseAt(200);
    expect([p.x, p.z]).toEqual([expect.closeTo(200, 1), expect.closeTo(0, 1)]);
    expect(p.heading).toBeCloseTo(0, 2); // east
    expect(line.poseAt(400 + 50 * Math.PI).heading).toBeCloseTo(Math.PI / 2, 1); // north, halfway round a left-hander
    expect(line.poseAt(200, 3).z).toBeCloseTo(-3, 1); // left of an eastbound car is north
  });
  it("measures curvature, positive to the left", () => {
    expect(line.curvatureAt(200)).toBeCloseTo(0, 4);
    expect(line.curvatureAt(400 + 157)).toBeCloseTo(1 / 100, 3);
  });
  it("is closed: the end of the lap meets the start, and any distance wraps", () => {
    const [a, b] = [line.poseAt(0), line.poseAt(OVAL_M)];
    expect(Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)).toBeLessThan(1e-6);
    expect(line.poseAt(-10).x).toBeCloseTo(line.poseAt(OVAL_M - 10).x, 6);
  });
  it("carries height, and slope with it", () => {
    expect(line.poseAt(OVAL_M / 4).y).toBeCloseTo(5, 1);
    expect(line.poseAt(20).slope).toBeGreaterThan(0.01);
    expect(new CircuitLine(oval()).hasElevation).toBe(false);
  });
});

describe("circuit meshes", () => {
  const layout = layOut(new CircuitLine(oval()), 5);
  const upward = (mesh: { position: Float32Array; index: Uint32Array }) => {
    const v = (i: number) => new Vector3().fromArray(mesh.position, mesh.index[i]! * 3);
    let up = 0;
    for (let i = 0; i < mesh.index.length; i += 3) {
      const [a, b, c] = [v(i), v(i + 1), v(i + 2)];
      if (b.sub(a).cross(c.sub(a)).y > 0) up++;
    }
    return up / (mesh.index.length / 3);
  };
  it("faces the road, kerbs and ground up", () => {
    expect(upward(roadMesh(layout))).toBe(1);
    expect(upward(kerbMesh(layout, 1))).toBeGreaterThan(0.6);
    expect(upward(vergeMesh(layout, 1))).toBeGreaterThan(0.7);
    expect(upward(vergeMesh(layout, -1))).toBeGreaterThan(0.7);
    expect(upward(groundMesh(layout).mesh)).toBe(1);
  });
  it("keeps the ground below the road everywhere", () => {
    const { position } = groundMesh(layout).mesh;
    for (let i = 1; i < position.length; i += 3) expect(position[i]).toBeLessThan(-1);
  });
  it("gives every section room beside the road and closes the loop", () => {
    for (const s of layout.sections) expect(Math.min(...s.room)).toBeGreaterThan(HALF_ROAD_M);
    const { position } = roadMesh(layout);
    expect(Array.from(position.slice(-3))).toEqual(Array.from(position.slice(12, 15)).map((v) => expect.closeTo(v, 3)));
    expect(barrierMesh(layout, 1).index.length).toBeGreaterThan(0);
  });
  it("leaves no bank hanging above the ground where one road runs high over another", () => {
    // Two straights 100 m apart, one 45 m above the other, as on the hill at Monaco.
    const o = oval();
    const half = (list: number[]) => list.map((v) => v / 2);
    const hill = layOut(new CircuitLine({ ...o, length_m: OVAL_M / 2, step_m: o.step_m / 2, x: half(o.x), y: half(o.y), z: o.y.map((v) => (v * 45) / 200), corners: [] }), 5);
    const { position } = groundMesh(hill).mesh;
    const cell = position[3]! - position[0]!;
    const across = Array.from(position).findIndex((v, i) => i > 0 && i % 3 === 0 && v === position[0]) / 3;
    const lowest = (x: number, z: number) => {
      const [i, j] = [Math.floor((x - position[0]!) / cell), Math.floor((z - position[2]!) / cell)];
      return Math.min(...[[0, 0], [1, 0], [0, 1], [1, 1]].map(([a, b]) => position[((j + b!) * across + i + a!) * 3 + 1]!));
    };
    expect(hill.sections.some((s) => s.drop > 20)).toBe(true);
    const blocks = cityBlocks(hill);
    expect(blocks.length).toBeGreaterThan(5);
    for (const b of blocks) expect(b.y).toBeLessThan(lowest(b.x, b.z));
    for (const side of [1, -1] as const) {
      const verge = vergeMesh(hill, side).position;
      const foot = side === 1 ? 0 : 4; // the outer end of each cross-section
      for (let v = foot * 3; v < verge.length; v += 15) expect(verge[v + 1]).toBeLessThan(lowest(verge[v]!, verge[v + 2]!));
    }
  });
  it("builds a bridge where the line crosses itself at another height", () => {
    const n = 400;
    const at = Array.from({ length: n }, (_, i) => (i / n) * 2 * Math.PI);
    const eight = new CircuitLine({ ...oval(), length_m: 2400, step_m: 6, x: at.map((t) => 400 * Math.sin(t)), y: at.map((t) => 200 * Math.sin(2 * t)), z: at.map((t) => 4 + 4 * Math.cos(t)), corners: [] });
    const bridged = layOut(eight, 6).sections.filter((s) => s.bridge);
    expect(bridged.length).toBeGreaterThan(0);
    for (const s of bridged) expect(s.pose.y).toBeGreaterThan(6); // only the upper road
  });
});

describe("ReplayLap", () => {
  const a = lap(40);
  it("maps time to distance and back", () => {
    expect(a.progressAt(10)).toBeCloseTo(OVAL_M / 4, 6);
    expect(a.timeAtProgress(OVAL_M / 4)).toBeCloseTo(10, 6);
    expect(a.progressAt(999)).toBeCloseTo(OVAL_M, 6);
  });
  it("never blends the brake or the gear", () => {
    for (let t = 0; t < 40; t += 0.37) {
      const r = a.read(t);
      expect([4, 7]).toContain(r.gear);
      expect(typeof r.brake).toBe("boolean");
    }
  });
  it("rolls the wheels by distance and steers by the bend", () => {
    const line = new CircuitLine(oval());
    const state = restingState();
    a.pose(a.timeAtProgress(557), line, state);
    expect(state.rolled_m / TYRE_RADIUS_M).toBeCloseTo(557 / TYRE_RADIUS_M, 3);
    expect(state.steer_rad).toBeCloseTo(Math.atan(WHEELBASE_M / 100), 3);
    expect(state.roll_rad).toBeGreaterThan(0); // leans out of a left-hander
    expect(Math.abs(state.roll_rad)).toBeLessThanOrEqual(0.009);
  });
});

describe("comparing two laps", () => {
  const [a, b] = [lap(40), lap(42)];
  it("keeps the sign convention: positive means A is ahead", () => {
    expect(positionGap(a, b)(20)).toBeCloseTo(1, 3);
    expect(positionGap(b, a)(20)).toBeCloseTo(-1, 3);
    expect(positionGap(a, b)(42)).toBeCloseTo(2, 3);
  });
  it("lines up by time or by place", () => {
    const engine = new ReplayEngine(new CircuitLine(oval()), a, b);
    engine.update(20, "time", "line");
    expect(engine.a.reading.progress_m - engine.b!.reading.progress_m).toBeCloseTo(OVAL_M / 2 - (OVAL_M * 20) / 42, 3);
    engine.update(20, "distance", "line");
    expect(engine.b!.reading.progress_m).toBeCloseTo(engine.a.reading.progress_m, 6);
    expect(engine.b!.t).toBeCloseTo(21, 6);
    expect(partnerTime("time", a, b, 20)).toBe(20);
  });
  it("draws cars apart only when asked, and alone in the middle", () => {
    const line = new CircuitLine(oval());
    const pair = new ReplayEngine(line, a, b);
    pair.update(5, "time", "apart");
    expect(pair.a.left).toBeGreaterThan(1);
    expect(pair.b!.left).toBeLessThan(-1);
    pair.update(5, "time", "measured");
    expect(pair.a.left).toBeCloseTo(0.5, 6);
    const solo = new ReplayEngine(line, a, null);
    solo.update(5, "time", "apart");
    expect(solo.a.left).toBe(0);
  });
  it("paints pedals per lap, and gains in the quicker car's colour", () => {
    const inputs = stripPaint("inputs", [a, b], ["#ff0000", "#0000ff"]);
    expect(inputs(100, "left")[1]).toBeGreaterThan(0.3); // full throttle: green
    expect(inputs(OVAL_M * 0.75, "left")[0]).toBeGreaterThan(0.5); // braking: red
    expect(stripPaint("gain", [a, b], ["#ff0000", "#0000ff"])(300, "left").slice(0, 3)).toEqual([1, 0, 0]);
    expect(stripPaint("gain", [b, a], ["#ff0000", "#0000ff"])(300, "left").slice(0, 3)).toEqual([0, 0, 1]);
  });
});

describe("cameras", () => {
  const line = new CircuitLine(oval((s) => 5 * Math.sin((s / OVAL_M) * 2 * Math.PI)));
  const engine = new ReplayEngine(line, lap(40), null);
  const subject = () => ({ progress_m: engine.a.reading.progress_m, left: 0, pose: engine.a.pose, speed_kph: 200 });
  it("always sees the car, from above the road, wherever it is", () => {
    for (const mode of CAMERA_MODES.filter((m) => m !== "free")) {
      const rig = new CameraRig(line);
      const camera = new PerspectiveCamera(50, 16 / 9, 0.25, 7000);
      for (let t = 0; t < 40; t += 0.9) {
        engine.update(t, "time", "line");
        rig.aim(camera, mode, subject(), t, 1 / 60, true);
        camera.updateMatrixWorld();
        const { x, y, z } = engine.a.pose;
        if (mode !== "onboard") {
          const seen = new Vector3(x, y + 0.5, z).project(camera);
          expect(Math.max(Math.abs(seen.x), Math.abs(seen.y)), `${mode} at ${t}`).toBeLessThan(0.9);
        }
        // Fixed cameras stand by their own piece of road, which may be lower than the car's.
        const { x: cx, y: cy, z: cz } = camera.position;
        const road = Array.from({ length: line.count }, (_, i) => line.station(i)).reduce((p, q) => (Math.hypot(q.x - cx, q.z - cz) < Math.hypot(p.x - cx, p.z - cz) ? q : p));
        expect(cy, `${mode} at ${t}`).toBeGreaterThan(road.y + 0.6);
      }
    }
  });
  it("is the same shot after any seek, so nothing has to catch up", () => {
    const [rig, camera] = [new CameraRig(line), new PerspectiveCamera()];
    const at = (t: number) => {
      engine.update(t, "time", "line");
      rig.aim(camera, "chase", subject(), t, 1 / 60, false);
      return camera.position.clone();
    };
    const first = at(12);
    at(33);
    expect(at(12).distanceTo(first)).toBeLessThan(1e-9);
  });
  it("eases between modes, and cuts when motion is reduced", () => {
    engine.update(12, "time", "line");
    const camera = new PerspectiveCamera();
    const rig = new CameraRig(line);
    rig.aim(camera, "chase", subject(), 12, 1 / 60, false);
    expect(rig.aim(camera, "helicopter", subject(), 12, 1 / 60, false)).toBe(true);
    let frames = 0;
    while (rig.aim(camera, "helicopter", subject(), 12, 1 / 60, false)) frames++;
    expect(frames).toBeLessThan(60);
    expect(rig.aim(camera, "chase", subject(), 12, 1 / 60, true)).toBe(false);
  });
  it("puts a trackside camera at least every 450 m or so", () => {
    const s = tracksidePosts(line).map((p) => p.s);
    s.forEach((v, i) => expect(((s[(i + 1) % s.length]! - v + OVAL_M) % OVAL_M) || OVAL_M).toBeLessThanOrEqual(451));
  });
});
