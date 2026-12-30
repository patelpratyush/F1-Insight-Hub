import {
  BufferAttribute, BufferGeometry, CanvasTexture, Color, InstancedBufferAttribute, InstancedMesh, LinearMipmapLinearFilter, MeshPhysicalMaterial,
  MeshStandardMaterial, NoColorSpace, DoubleSide,
} from "three";
import type { CarTemplate } from "../car/car-model";
import { LIVERY_FUNCTIONS, PATTERN_INDEX } from "../car/livery-shader";
import { CARBON, drawDecal, onSurface, sharedMaterials, type MaterialName } from "../car/materials";
import type { Livery } from "../types";

/** What decides a vertex's colour. */
const KIND = { fixed: 0, paint: 1, accent: 2, primary: 3 } as const;
const COLOURED: Partial<Record<MaterialName, number>> = { paint: KIND.paint, trim: KIND.accent, helmet: KIND.accent, suit: KIND.primary, compound: KIND.fixed };

/** The whole car as one buffer. The base colour, roughness and metalness of each part travel with its vertices. */
export function mergeCar(template: CarTemplate): BufferGeometry {
  const meshes = template.parts.flatMap((p) => p.meshes);
  const vertices = meshes.reduce((n, m) => n + m.geometry.getAttribute("position").count, 0);
  const position = new Float32Array(vertices * 3);
  const normal = new Float32Array(vertices * 3);
  const base = new Float32Array(vertices * 3);
  const surface = new Float32Array(vertices * 3);
  const index: number[] = [];
  const shared = sharedMaterials();
  let at = 0;
  for (const { geometry, material } of meshes) {
    const pos = geometry.getAttribute("position");
    const nor = geometry.getAttribute("normal");
    const shade = geometry.getAttribute("color");
    const look = shared[material as MaterialName] as MeshStandardMaterial | undefined;
    const kind = COLOURED[material as MaterialName] ?? KIND.fixed;
    const color = material === "compound" ? new Color("#5b6068") : (look?.color ?? new Color(1, 1, 1));
    for (let i = 0; i < pos.count; i++) {
      const o = (at + i) * 3;
      position.set([pos.getX(i), pos.getY(i), pos.getZ(i)], o);
      normal.set([nor.getX(i), nor.getY(i), nor.getZ(i)], o);
      const occlusion = shade ? shade.getX(i) : 1;
      base.set([color.r * occlusion, color.g * occlusion, color.b * occlusion], o);
      surface.set([kind, look?.roughness ?? 0.38, look?.metalness ?? 0], o);
    }
    const idx = geometry.getIndex();
    for (let i = 0; i < (idx?.count ?? pos.count); i++) index.push(at + (idx ? idx.getX(i) : i));
    at += pos.count;
  }
  const merged = new BufferGeometry();
  merged.setAttribute("position", new BufferAttribute(position, 3));
  merged.setAttribute("normal", new BufferAttribute(normal, 3));
  merged.setAttribute("aBase", new BufferAttribute(base, 3));
  merged.setAttribute("aSurface", new BufferAttribute(surface, 3));
  merged.setIndex(index);
  return merged;
}

export interface FieldCar {
  livery: Livery;
  number: string;
  code: string;
}

const CELL = 256;
const COLS = 8;

function decalAtlas(cars: readonly FieldCar[]): { texture: CanvasTexture; rows: number; redraw: () => void } {
  const rows = Math.max(1, Math.ceil(cars.length / COLS));
  const canvas = document.createElement("canvas");
  canvas.width = COLS * CELL;
  canvas.height = rows * CELL;
  const one = document.createElement("canvas");
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = NoColorSpace;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.anisotropy = 4;
  const redraw = () => {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    cars.forEach((car, i) => {
      drawDecal(one, car.number, car.code);
      ctx.drawImage(one, (i % COLS) * CELL, (rows - 1 - Math.floor(i / COLS)) * CELL, CELL, CELL);
    });
    texture.needsUpdate = true;
  };
  redraw();
  return { texture, rows, redraw };
}

/** Every car on the grid in one draw call, each in its own colours, number and code. */
export class FieldMesh {
  readonly mesh: InstancedMesh<BufferGeometry, MeshPhysicalMaterial>;
  private readonly extra: InstancedBufferAttribute;
  private readonly decal: ReturnType<typeof decalAtlas>;

  constructor(template: CarTemplate, cars: readonly FieldCar[]) {
    const geometry = mergeCar(template);
    const colours = (pick: (l: Livery) => string) => new InstancedBufferAttribute(new Float32Array(cars.flatMap((c) => new Color(pick(c.livery)).toArray())), 3);
    geometry.setAttribute("aPrimary", colours((l) => l.primary));
    geometry.setAttribute("aSecondary", colours((l) => l.secondary));
    geometry.setAttribute("aAccent", colours((l) => l.accent));
    geometry.setAttribute("aInk", colours((l) => l.ink));
    // Pattern, decal column and row, how lit the car is.
    this.extra = new InstancedBufferAttribute(new Float32Array(cars.flatMap((c, i) => [PATTERN_INDEX[c.livery.pattern], i % COLS, Math.floor(i / COLS), 1])), 4);
    geometry.setAttribute("aExtra", this.extra);
    this.decal = decalAtlas(cars);
    this.mesh = new InstancedMesh(geometry, fieldMaterial(this.decal.texture, this.decal.rows), cars.length);
    this.mesh.userData.cars = { count: cars.length, detail: "grid" };
    this.mesh.frustumCulled = false; // the cars move apart; the bounds don't follow
  }

  /** Once the site's own typeface has loaded. */
  redrawDecals(): void {
    this.decal.redraw();
  }

  /** 1 as normal, lower for cars that are out of the race. */
  setLight(car: number, light: number): void {
    if (this.extra.getW(car) === light) return;
    this.extra.setW(car, light);
    this.extra.needsUpdate = true;
  }

  dispose(): void {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
    this.decal.texture.dispose();
    this.mesh.dispose();
  }
}

function fieldMaterial(decal: CanvasTexture, rows: number): MeshPhysicalMaterial {
  const m = new MeshPhysicalMaterial({ clearcoat: 0.7, clearcoatRoughness: 0.1, side: DoubleSide });
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uDecal = { value: decal };
    onSurface(
      shader,
      /* glsl */ `
        varying vec3 uPrimary; varying vec3 uSecondary; varying vec3 uAccent; varying vec3 uInk; varying vec4 vExtra; varying vec3 vBase; varying vec3 vSurface;
        uniform sampler2D uDecal;
        #define uPattern vExtra.x
        vec2 decalAt(vec2 uv) { return (floor(vExtra.yz + 0.5) + clamp(uv, 0.004, 0.996)) / vec2(${COLS}.0, ${rows}.0); }
        ${LIVERY_FUNCTIONS}`,
      /* glsl */ `
        float shade = 1.0;
        carbonAmount = 0.0;
        if (vSurface.x < 0.5) diffuseColor.rgb = vBase;
        else {
          shade = vBase.r;
          if (vSurface.x < 1.5) {
            vec4 skin = livery(vCarAt, normalize(vCarNormal));
            carbonAmount = skin.a;
            diffuseColor.rgb = mix(skin.rgb, vec3(${CARBON.r.toFixed(4)}, ${CARBON.g.toFixed(4)}, ${CARBON.b.toFixed(4)}), skin.a) * shade;
          } else diffuseColor.rgb = (vSurface.x < 2.5 ? uAccent : uPrimary) * shade;
        }
        diffuseColor.rgb *= vExtra.w;`,
    );
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", /* glsl */ `#include <common>
        attribute vec3 aBase; attribute vec3 aSurface; attribute vec3 aPrimary; attribute vec3 aSecondary; attribute vec3 aAccent; attribute vec3 aInk; attribute vec4 aExtra;
        varying vec3 uPrimary; varying vec3 uSecondary; varying vec3 uAccent; varying vec3 uInk; varying vec4 vExtra; varying vec3 vBase; varying vec3 vSurface;`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        uPrimary = aPrimary; uSecondary = aSecondary; uAccent = aAccent; uInk = aInk; vExtra = aExtra; vBase = aBase; vSurface = aSurface;`);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = vSurface.y;")
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = vSurface.z;");
  };
  m.customProgramCacheKey = () => `f1-field-${rows}`;
  return m;
}
