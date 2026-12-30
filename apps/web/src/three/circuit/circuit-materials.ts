import { CanvasTexture, Color, DoubleSide, MeshBasicMaterial, MeshStandardMaterial, RepeatWrapping, SRGBColorSpace, type Texture } from "three";
import type { TelemetryCircuit } from "@f1/contract";
import { HALF_ROAD_M } from "./circuit-geometry";

function canvasTexture(w: number, h: number, draw: (ctx: CanvasRenderingContext2D) => void): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (ctx) draw(ctx);
  const t = new CanvasTexture(canvas);
  t.colorSpace = SRGBColorSpace;
  t.wrapS = t.wrapT = RepeatWrapping;
  t.anisotropy = 8;
  return t;
}

const kerbTexture = () => canvasTexture(8, 64, (ctx) => {
  ctx.fillStyle = "#b3202a";
  ctx.fillRect(0, 0, 8, 32);
  ctx.fillStyle = "#d9d9d6";
  ctx.fillRect(0, 32, 8, 32);
});

const NOISE = /* glsl */ `
  // Integer hash: distances run to tens of thousands here, where the usual float tricks show a weave.
  float hash(vec2 p) {
    uvec2 q = uvec2(ivec2(p)) * uvec2(1597334673u, 3812015801u);
    uint n = (q.x ^ q.y) * 1597334673u;
    return float(n >> 8) / 16777215.0;
  }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
  }
`;

/** A standard material whose colour is worked out from the metres across and along stored in uv. */
function painted(options: { roughness: number; doubleSide?: boolean; attributes?: string; vertex?: string; colour: string; uniforms?: Record<string, { value: unknown }> }): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ color: "#fff", roughness: options.roughness, metalness: 0, ...(options.doubleSide ? { side: DoubleSide } : {}) });
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, options.uniforms);
    const varying = "varying vec2 vRoad;\n";
    shader.vertexShader = varying + (options.attributes ?? "") + shader.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>\nvRoad = uv;\n${options.vertex ?? ""}`);
    shader.fragmentShader = `${varying}${(options.attributes ?? "").replace(/attribute[^;]*;/g, "")}uniform float uLength; uniform vec2 uSectors;\n${NOISE}${shader.fragmentShader.replace(
      "#include <color_fragment>",
      `#include <color_fragment>
       vec2 px = max(fwidth(vRoad), vec2(1e-4));
       float far = clamp(px.y * 1.2, 0.0, 1.0);
       ${options.colour}`,
    )}`;
  };
  m.customProgramCacheKey = () => options.colour;
  return m;
}

/** Seen from above, a cliff has almost no width to spread a pattern over, so steep ground takes its grain from height instead. */
const STEEP = {
  attributes: "varying float vSteep; varying float vHigh;\n",
  vertex: "vSteep = 1.0 - abs(normal.y); vHigh = position.y;",
};

type Setting = NonNullable<TelemetryCircuit["setting"]>;
/** Dark and light shades of the open ground, linear. */
const GROUND: Record<Setting["surroundings"], [dark: string, light: string]> = {
  parkland: ["0.082, 0.112, 0.045", "0.122, 0.142, 0.062"],
  desert: ["0.300, 0.222, 0.138", "0.395, 0.305, 0.200"],
  urban: ["0.120, 0.120, 0.122", "0.178, 0.176, 0.170"],
};
/** Where hard run-off beside the road gives way to open ground, metres from its edge. */
const PAVED_M: Record<Setting["kind"], number> = { permanent: 2.3, hybrid: 5, street: 40 };

export interface CircuitMaterials {
  road: MeshStandardMaterial;
  verge: MeshStandardMaterial;
  ground: MeshStandardMaterial;
  kerb: MeshStandardMaterial;
  barrier: MeshStandardMaterial;
  concrete: MeshStandardMaterial;
  fence: MeshBasicMaterial;
  building: MeshStandardMaterial;
  dispose: () => void;
}

export function createCircuitMaterials(length: number, sectors: readonly number[], setting: Setting | null): CircuitMaterials {
  const [dark, light] = GROUND[setting?.surroundings ?? "parkland"];
  const paved = PAVED_M[setting?.kind ?? "permanent"];
  const wall = setting?.kind === "street";
  const uniforms = { uLength: { value: length }, uSectors: { value: [sectors[0] ?? -100, sectors[1] ?? -100] } };
  const road = painted({
    roughness: 0.93,
    uniforms,
    attributes: "attribute vec4 aLeft; attribute vec4 aRight; varying vec4 vLeft; varying vec4 vRight;\n",
    vertex: "vLeft = aLeft; vRight = aRight;",
    colour: /* glsl */ `
      float a = vRoad.x, s = vRoad.y;
      float grain = mix(noise(vRoad * 34.0) * 0.5 + noise(vRoad * 11.0) * 0.5, 0.5, far);
      float patchy = noise(vec2(a * 0.35, s * 0.045));
      vec3 c = vec3(0.105, 0.107, 0.112) * (0.72 + 0.4 * grain + 0.28 * patchy);
      // Rubber where the cars run, which is what this line was measured from.
      c *= 1.0 - 0.30 * exp(-pow(abs(abs(a) - 0.78) / 0.42, 2.0)) - 0.10 * exp(-a * a / 5.0);
      float aa = px.x;
      // A strip either side for whatever the page wants to show about each lap.
      float strip = smoothstep(4.35 - aa, 4.35 + aa, abs(a)) * (1.0 - smoothstep(5.35 - aa, 5.35 + aa, abs(a)));
      vec4 tint = a > 0.0 ? vLeft : vRight;
      c = mix(c, tint.rgb, strip * tint.a * (0.86 + 0.14 * grain));
      float white = smoothstep(${(HALF_ROAD_M - 0.32).toFixed(2)} - aa, ${(HALF_ROAD_M - 0.32).toFixed(2)} + aa, abs(a)) * (1.0 - smoothstep(${(HALF_ROAD_M - 0.14).toFixed(2)} - aa, ${(HALF_ROAD_M - 0.14).toFixed(2)} + aa, abs(a)));
      c = mix(c, vec3(0.62), white * 0.9);
      // Chequered line at the start, two thin yellow lines where sector times change.
      float line = min(s, uLength - s);
      if (line < 0.9) c = mix(c, vec3(mix(0.03, 0.72, mod(floor(a / 0.6) + floor((s < 5.0 ? s : s - uLength) / 0.6), 2.0))), 0.95);
      float sector = min(abs(s - uSectors.x), abs(s - uSectors.y));
      c = mix(c, vec3(0.75, 0.55, 0.05), 1.0 - smoothstep(0.16, 0.16 + px.y, sector));
      diffuseColor.rgb = c;`,
  });
  const verge = painted({
    roughness: 1,
    uniforms,
    ...STEEP,
    colour: /* glsl */ `
      float out_ = abs(vRoad.x) - ${HALF_ROAD_M.toFixed(1)};
      float steep = smoothstep(0.3, 0.6, vSteep);
      float n = mix(mix(noise(vRoad * 7.0), noise(vec2(vRoad.y, vHigh) * 1.7), steep), 0.5, far);
      float wide = noise(vRoad * 0.12);
      vec3 grass = mix(vec3(${dark}), vec3(${light}), wide) * (0.62 + 0.76 * n);
      vec3 hard = vec3(0.17, 0.168, 0.16) * (0.8 + 0.35 * n);
      diffuseColor.rgb = mix(hard, grass, smoothstep(${(paved - 0.2).toFixed(1)}, ${(paved + 0.2).toFixed(1)}, out_ + 0.25 * n));`,
  });
  const ground = painted({
    roughness: 1,
    uniforms,
    ...STEEP,
    colour: /* glsl */ `
      float steep = smoothstep(0.3, 0.6, vSteep);
      float n = mix(mix(noise(vRoad * 1.7), noise(vec2(vRoad.x + vRoad.y, vHigh) * 1.7), steep), 0.5, far);
      float wide = noise(vRoad * 0.011) * 0.6 + noise(vRoad * 0.05) * 0.4;
      diffuseColor.rgb = mix(vec3(${dark}) * 0.92, vec3(${light}), wide) * (0.75 + 0.5 * n);`,
  });
  const barrier = painted({
    roughness: 0.55,
    doubleSide: true,
    uniforms,
    colour: /* glsl */ `
      float post = 1.0 - smoothstep(0.06, 0.06 + px.y, abs(mod(vRoad.y, 4.0) - 2.0));
      vec3 c = vec3(${wall ? "0.50, 0.50, 0.49" : "0.36, 0.37, 0.385"}) * (0.9 + 0.2 * noise(vec2(vRoad.y * 0.4, 3.0)));
      diffuseColor.rgb = mix(c, vec3(0.12), post * (1.0 - far));`,
  });
  const stripes: Texture = kerbTexture();
  stripes.repeat.set(1, 1 / 3);
  const kerb = new MeshStandardMaterial({ map: stripes, roughness: 0.75 });
  const concrete = new MeshStandardMaterial({ color: new Color("#6d6f73"), roughness: 0.9, side: DoubleSide });
  // Too fine a mesh to draw: seen from a car it is a grey veil.
  const fence = new MeshBasicMaterial({ color: "#5b636c", transparent: true, opacity: 0.2, side: DoubleSide, depthWrite: false });
  const building = new MeshStandardMaterial({ roughness: 0.85 });
  building.onBeforeCompile = (shader) => {
    shader.vertexShader = `varying vec3 vWall;\n${shader.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
      #ifdef USE_INSTANCING
        vWall = vec3(position.x * length(instanceMatrix[0].xyz), (position.y + 0.5) * length(instanceMatrix[1].xyz), position.z * length(instanceMatrix[2].xyz));
        if (abs(normal.x) > 0.5) vWall.x = 0.0; else if (abs(normal.z) > 0.5) vWall.z = 0.0; else vWall.y = -1.0;
      #endif`)}`;
    shader.fragmentShader = `varying vec3 vWall;\n${shader.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
      vec2 cell = vec2(vWall.x + vWall.z, vWall.y) / vec2(3.1, 3.4);
      float soft = clamp(max(fwidth(cell.x), fwidth(cell.y)) * 1.6, 0.0, 1.0);
      vec2 f = abs(fract(cell) - 0.5);
      float window = vWall.y < 0.0 ? 0.0 : mix(step(f.x, 0.27) * step(f.y, 0.24), 0.26, soft);
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.055, 0.07, 0.09), window * 0.85);`)}`;
  };
  const all = [road, verge, ground, kerb, barrier, concrete, fence, building];
  return {
    road, verge, ground, kerb, barrier, concrete, fence, building,
    dispose: () => {
      stripes.dispose();
      for (const m of all) m.dispose();
    },
  };
}
