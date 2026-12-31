import type { TelemetryCircuit } from "@f1/contract";
import type { CircuitLine, Pose } from "./circuit-line";

/**
 * Turns a circuit's line into meshes. Only the line, its height and the corners come from data. The road width,
 * kerbs, verges, barriers and ground are a schematic of a generic circuit, and the page says so.
 */
export const HALF_ROAD_M = 6;
const VERGE_M = 22;

export type Kind = NonNullable<TelemetryCircuit["setting"]>["kind"];
/** How far the barrier stands from the middle of the road, and how high its fence goes. Typical of each kind of circuit, not measured. */
export const SURROUND: Record<Kind, { barrier_m: number; fence_m: number }> = {
  permanent: { barrier_m: 14, fence_m: 0 },
  hybrid: { barrier_m: 9.5, fence_m: 3.4 },
  street: { barrier_m: 7.6, fence_m: 3.8 },
};
/** Two roads this far apart in height cross as a bridge rather than meeting. */
const BRIDGE_M = 3;
/** A road this close can pull the ground beside another one down to its own height: the ground's reach plus its largest cells. */
const DROP_REACH_M = 110;

export interface MeshData {
  position: Float32Array;
  /** Metres across (left positive), metres along. */
  uv: Float32Array;
  index: Uint32Array;
}

interface Section {
  s: number;
  pose: Pose;
  /** Clear ground to the left and right of the line before another road or the inside of the bend. */
  room: [number, number];
  bridge: boolean;
  /** How far below this road the lowest one nearby runs. The ground follows that one, so the bank has to reach it. */
  drop: number;
}

export interface Layout {
  line: CircuitLine;
  sections: Section[];
  step: number;
  kind: Kind;
}

const apart = (a: number, b: number, length: number) => {
  const d = Math.abs(a - b);
  return Math.min(d, length - d);
};

/** Cross-sections every `step_m` or so, each knowing how much space it has on either side. */
export function layOut(line: CircuitLine, step_m: number): Layout {
  const n = Math.max(24, Math.round(line.length / step_m));
  const step = line.length / n;
  const poses = Array.from({ length: n }, (_, i) => line.poseAt(i * step));

  const CELL = 12;
  const cells = new Map<string, number[]>();
  poses.forEach((p, i) => {
    const key = `${Math.floor(p.x / CELL)},${Math.floor(p.z / CELL)}`;
    const list = cells.get(key);
    if (list) list.push(i);
    else cells.set(key, [i]);
  });
  const near = (x: number, z: number, reach: number, visit: (j: number) => void) => {
    const r = Math.ceil(reach / CELL);
    const cx = Math.floor(x / CELL);
    const cz = Math.floor(z / CELL);
    for (let a = cx - r; a <= cx + r; a++) for (let b = cz - r; b <= cz + r; b++) {
      for (const j of cells.get(`${a},${b}`) ?? []) if (Math.hypot(poses[j]!.x - x, poses[j]!.z - z) <= reach) visit(j);
    }
  };

  const bridge = poses.map(() => false);
  poses.forEach((p, i) => near(p.x, p.z, HALF_ROAD_M * 2 + 4, (j) => {
    if (apart(i * step, j * step, line.length) > 80 && p.y - poses[j]!.y > BRIDGE_M) bridge[i] = true;
  }));

  const limit = (i: number, side: 1 | -1): number => {
    const p = poses[i]!;
    let free = VERGE_M;
    const k = line.curvatureAt(i * step) * side;
    if (k > 0.004) free = Math.min(free, Math.max(HALF_ROAD_M + 1.2, 0.8 / k));
    if (bridge[i]) return HALF_ROAD_M + 1.2;
    const nx = Math.sin(p.heading) * -side;
    const nz = Math.cos(p.heading) * -side;
    for (let d = HALF_ROAD_M + 1; d <= free; d += 2) {
      let hit = false;
      near(p.x + nx * d, p.z + nz * d, HALF_ROAD_M + 2, (j) => {
        if (apart(i * step, j * step, line.length) > 45 && !bridge[j]) hit = true;
      });
      if (hit) return Math.max(HALF_ROAD_M + 0.6, d - 1.5);
    }
    return free;
  };
  const reach = Math.max(1, Math.round(14 / step));
  const smooth = (raw: number[]) => {
    const at = (list: number[], i: number) => list[((i % n) + n) % n]!;
    const low = raw.map((_, i) => {
      let m = Infinity;
      for (let k = -reach; k <= reach; k++) m = Math.min(m, at(raw, i + k));
      return m;
    });
    // Averaging minima over the same reach never exceeds the limit itself.
    return low.map((_, i) => {
      let sum = 0;
      for (let k = -reach; k <= reach; k++) sum += at(low, i + k);
      return sum / (2 * reach + 1);
    });
  };
  const others = poses.filter((_, i) => i % Math.max(1, Math.round(15 / step)) === 0);
  const drop = poses.map((p) => others.reduce((most, o) => (Math.hypot(o.x - p.x, o.z - p.z) < DROP_REACH_M ? Math.max(most, p.y - o.y) : most), 0));
  const left = smooth(poses.map((_, i) => limit(i, 1)));
  const right = smooth(poses.map((_, i) => limit(i, -1)));
  return { line, step, kind: line.source.setting?.kind ?? "permanent", sections: poses.map((pose, i) => ({ s: i * step, pose, room: [left[i]!, right[i]!], bridge: bridge[i]!, drop: drop[i]! })) };
}

/** Metres to the left of the line and metres up, for each vertex across a section. */
type Profile = (section: Section, index: number) => readonly (readonly [left: number, up: number])[] | null;

/** Sweeps a profile along the circuit. A null profile leaves a gap. */
export function sweep(layout: Layout, across: number, profile: Profile): MeshData {
  const { sections, line } = layout;
  const position: number[] = [];
  const uv: number[] = [];
  const index: number[] = [];
  let before = false;
  for (let i = 0; i <= sections.length; i++) {
    const section = sections[i % sections.length]!;
    const points = profile(section, i % sections.length);
    if (!points) {
      before = false;
      continue;
    }
    const { x, y, z, heading } = section.pose;
    const [nx, nz] = [-Math.sin(heading), -Math.cos(heading)];
    const base = position.length / 3;
    for (const [left, up] of points) {
      position.push(x + nx * left, y + up, z + nz * left);
      uv.push(left, i === sections.length ? line.length : section.s);
    }
    if (before) {
      for (let k = 0; k < across - 1; k++) {
        const [a, b, c, d] = [base - across + k, base - across + k + 1, base + k, base + k + 1];
        index.push(a, b, c, b, d, c);
      }
    }
    before = true;
  }
  return { position: new Float32Array(position), uv: new Float32Array(uv), index: new Uint32Array(index) };
}

export function roadMesh(layout: Layout): MeshData {
  // From right to left, so the triangles face up.
  return sweep(layout, 5, () => [[HALF_ROAD_M, 0], [HALF_ROAD_M / 2, 0], [0, 0], [-HALF_ROAD_M / 2, 0], [-HALF_ROAD_M, 0]]);
}

const fall = (from: number, to: number) => -0.02 - (to - from) * 0.055;

export function vergeMesh(layout: Layout, side: 1 | -1): MeshData {
  return sweep(layout, 5, ({ room, bridge, drop }) => {
    const edge = HALF_ROAD_M - 0.05;
    const out = side === 1 ? room[0] : room[1];
    const skirt = bridge ? -1.1 : -9 - drop;
    // Next to another road the bank drops almost straight, so it can't cover a road running below.
    const spread = bridge ? 0.1 : out > VERGE_M - 2 ? 5 : 0.7;
    const inner = Math.min(out, edge + 2.4);
    const points = [[edge, -0.02], [inner, fall(edge, inner)], [out, fall(edge, out)], [out + spread * 0.24, skirt * 0.25], [out + spread, skirt]] as const;
    return side === 1 ? [...points].reverse() : points.map(([d, up]) => [-d, up] as const);
  });
}

/** The underside of a bridge. */
export function deckMesh(layout: Layout): MeshData {
  return sweep(layout, 2, ({ bridge }) => (bridge ? [[-HALF_ROAD_M - 1.3, -1.1], [HALF_ROAD_M + 1.3, -1.1]] : null));
}

export function barrierMesh(layout: Layout, side: 1 | -1): MeshData {
  return sweep(layout, 4, ({ room, bridge }) => {
    const free = side === 1 ? room[0] : room[1];
    if (!bridge && free < HALF_ROAD_M + 1) return null; // no space between two roads
    const d = Math.min(SURROUND[layout.kind].barrier_m, free - 0.35);
    const y = fall(HALF_ROAD_M, d) - 0.1;
    return ([[d, y], [d, y + 1.05], [d + 0.3, y + 1.05], [d + 0.3, y - 0.6]] as const).map(([o, up]) => [o * side, up] as const);
  });
}

/** The catch fence on top of the barrier. Permanent circuits only have one by the stands, so they get none here. */
export function fenceMesh(layout: Layout, side: 1 | -1): MeshData {
  const { barrier_m, fence_m } = SURROUND[layout.kind];
  return sweep(layout, 2, ({ room, bridge }) => {
    const free = side === 1 ? room[0] : room[1];
    if (fence_m === 0 || bridge || free < HALF_ROAD_M + 1) return null;
    const d = Math.min(barrier_m, free - 0.35) + 0.15;
    const y = fall(HALF_ROAD_M, d) + 0.95;
    return [[d * side, y], [d * side, y + fence_m - 1]];
  });
}

export interface Block { x: number; y: number; z: number; heading: number; width: number; height: number; depth: number }

/** Plain blocks behind the fences of a city circuit. They stand for "there are buildings here" and copy no real one. */
export function cityBlocks(layout: Layout): Block[] {
  const { line, sections } = layout;
  const roads = sections.filter((_, i) => i % Math.max(1, Math.round(10 / layout.step)) === 0);
  const random = (n: number) => {
    const v = Math.sin(n * 127.1 + 311.7) * 43758.5453;
    return v - Math.floor(v);
  };
  const out: Block[] = [];
  const count = Math.floor(line.length / 34);
  for (let i = 0; i < count; i++) for (const side of [1, -1] as const) {
    const seed = i * 2 + (side + 1) / 2;
    if (random(seed + 900) < 0.22) continue;
    const width = 16 + random(seed) * 16;
    const depth = 12 + random(seed + 50) * 14;
    const p = line.poseAt(i * 34, side * (24 + depth / 2 + random(seed + 100) * 22));
    const reach = Math.hypot(width, depth) / 2;
    if (roads.some((r) => Math.hypot(r.pose.x - p.x, r.pose.z - p.z) < reach + 13)) continue;
    if (out.some((b) => Math.hypot(b.x - p.x, b.z - p.z) < reach + Math.hypot(b.width, b.depth) / 2 - 4)) continue;
    const under = 6 + sections[Math.round((i * 34) / layout.step) % sections.length]!.drop; // down to the ground, however far that is
    out.push({ x: p.x, y: p.y - under, z: p.z, heading: p.heading, width, depth, height: under + 9 + random(seed + 200) ** 2 * 34 });
  }
  return out;
}

/** Kerbs inside each detected corner and on its way out. */
export function kerbMesh(layout: Layout, side: 1 | -1): MeshData {
  const { line, sections } = layout;
  const spans = line.source.corners.flatMap((c) => {
    const inside = c.direction === "left" ? 1 : -1;
    return inside === side
      ? [[(c.start_m + c.apex_m * 2) / 3, (c.end_m + c.apex_m * 2) / 3] as const]
      : [[c.end_m - 22, c.end_m + 28] as const, [c.start_m - 18, c.start_m + 14] as const];
  });
  const within = (s: number) => spans.some(([from, to]) => [s, s - line.length, s + line.length].some((v) => v >= from && v <= to));
  return sweep(layout, 4, (section, i) => {
    const free = side === 1 ? section.room[0] : section.room[1];
    if (free < HALF_ROAD_M + 1.1 || !within(sections[i]!.s)) return null;
    const points = [[HALF_ROAD_M - 0.02, 0.004], [HALF_ROAD_M + 0.35, 0.035], [HALF_ROAD_M + 1, 0.05], [HALF_ROAD_M + 1.08, -0.2]] as const;
    return side === 1 ? [...points].reverse() : points.map(([d, up]) => [-d, up] as const);
  });
}

export interface Ground {
  mesh: MeshData;
  centre: { x: number; y: number; z: number };
  radius: number;
}

/** Ground that follows the road's height nearby and settles to the average far away. */
export function groundMesh(layout: Layout): Ground {
  const places = layout.sections.filter((_, i) => i % Math.max(1, Math.round(16 / layout.step)) === 0).map((s) => ({ ...s.pose, bridge: s.bridge }));
  const xs = places.map((p) => p.x);
  const zs = places.map((p) => p.z);
  const [minX, maxX, minZ, maxZ] = [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)];
  const mean = places.reduce((t, p) => t + p.y, 0) / places.length;
  const margin = 700;
  const cell = Math.max(16, (Math.max(maxX - minX, maxZ - minZ) + margin * 2) / 170);
  const nx = Math.ceil((maxX - minX + margin * 2) / cell) + 1;
  const nz = Math.ceil((maxZ - minZ + margin * 2) / cell) + 1;
  const position = new Float32Array(nx * nz * 3);
  const uv = new Float32Array(nx * nz * 2);
  const index: number[] = [];
  const close = (VERGE_M + cell * 1.5) ** 2;
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {
    const x = minX - margin + i * cell;
    const z = minZ - margin + j * cell;
    let sum = mean * 1e-9;
    let weight = 1e-9;
    let ceiling = Infinity;
    for (const p of places) {
      if (p.bridge) continue;
      const d2 = (p.x - x) ** 2 + (p.z - z) ** 2;
      const w = 1 / (d2 * d2 + 400);
      sum += p.y * w;
      weight += w;
      if (d2 < close && p.y < ceiling) ceiling = p.y;
    }
    const at = j * nx + i;
    position.set([x, Math.min(sum / weight - 1.6, ceiling - 1.9), z], at * 3);
    uv.set([x, z], at * 2);
    if (i > 0 && j > 0) {
      const [a, b, c, d] = [at - nx - 1, at - nx, at - 1, at];
      index.push(a, c, b, b, c, d);
    }
  }
  return {
    mesh: { position, uv, index: new Uint32Array(index) },
    centre: { x: (minX + maxX) / 2, y: mean, z: (minZ + maxZ) / 2 },
    radius: Math.hypot(maxX - minX, maxZ - minZ) / 2,
  };
}
