import {
  CanvasTexture, Color, DoubleSide, LinearFilter, LinearMipmapLinearFilter, MeshPhysicalMaterial, MeshStandardMaterial, NoColorSpace,
  type Material, type WebGLProgramParametersWithUniforms,
} from "three";
import { COMPOUNDS, type Compound, type Livery } from "../types";
import { LIVERY_FUNCTIONS, LIVERY_UNIFORMS, PATTERN_INDEX } from "./livery-shader";

export type MaterialName =
  | "paint" | "carbon" | "arms" | "rubber" | "compound" | "metal" | "satin" | "trim" | "upholstery" | "screen" | "mirror"
  | "lamp" | "exhaust" | "helmet" | "visor" | "suit" | "glove" | "pu" | "pu_electric";

export const CARBON = new Color(0x26292a);

/**
 * A 2x2 twill woven from the surface's position. It needs no UVs or texture and fades out before the
 * threads get finer than the pixels, so it never shimmers.
 */
const WEAVE = /* glsl */ `
  {
    vec3 facing = abs(vCarNormal);
    vec3 across = vec3(1.0, 0.0, 0.0);
    vec3 along = vec3(0.0, 0.0, 1.0);
    if (facing.z > facing.y && facing.z > facing.x) along = vec3(0.0, 1.0, 0.0);
    else if (facing.x > facing.y) across = vec3(0.0, 1.0, 0.0);
    vec2 tow = vec2(dot(vCarAt, across), dot(vCarAt, along)) / 0.0125;
    float seen = carbonAmount * (1.0 - smoothstep(0.35, 0.95, length(fwidth(vCarAt)) / 0.0125));
    vec2 cell = floor(tow);
    vec2 within = fract(tow) - 0.5;
    float top = step(mod(cell.x + cell.y, 4.0), 1.5);
    diffuseColor.rgb *= mix(1.0, mix(0.62, 1.75, top), seen);
    vec3 lean = top > 0.5 ? across * within.x : along * within.y;
    normal = normalize(normal + (normalMatrix * lean) * 0.5 * seen);
  }
`;

export function onSurface(shader: WebGLProgramParametersWithUniforms, header: string, colour: string) {
  shader.vertexShader = shader.vertexShader
    .replace("#include <common>", "#include <common>\nvarying vec3 vCarAt;\nvarying vec3 vCarNormal;")
    .replace("#include <begin_vertex>", "#include <begin_vertex>\nvCarAt = position;\nvCarNormal = objectNormal;");
  shader.fragmentShader = shader.fragmentShader
    .replace("#include <common>", `#include <common>\nvarying vec3 vCarAt;\nvarying vec3 vCarNormal;\nuniform mat3 normalMatrix;\n${header}`)
    .replace("#include <color_fragment>", `float carbonAmount = 1.0;\n${colour}\n#include <color_fragment>`)
    .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>\n${WEAVE}`);
}

/** Bare carbon with the weave. */
function carbonMaterial(): MeshPhysicalMaterial {
  const m = new MeshPhysicalMaterial({ color: CARBON, roughness: 0.52, clearcoat: 0.28, clearcoatRoughness: 0.28, envMapIntensity: 0.7, side: DoubleSide });
  m.onBeforeCompile = (shader) => onSurface(shader, "", "");
  m.customProgramCacheKey = () => "f1-carbon";
  return m;
}

const decalFont = () => {
  const site = getComputedStyle(document.documentElement).getPropertyValue("--font-saira-condensed").trim();
  return `${site ? `${site}, ` : ""}"Arial Narrow", sans-serif`;
};

/** Number and driver code, white on black: upper half the number, lower half the code. */
export function drawDecal(canvas: HTMLCanvasElement, number: string, code: string): void {
  canvas.width = canvas.height = 512;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const family = decalFont();
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = "#fff";
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  const fit = (text: string, size: number, bottom: number, height: number) => {
    ctx.font = `italic 700 ${size}px ${family}`;
    const m = ctx.measureText(text);
    const k = Math.min(1, 470 / m.width);
    const tall = m.actualBoundingBoxAscent || size * 0.7;
    ctx.save();
    ctx.translate(256, bottom - (height - tall) / 2);
    ctx.scale(k, 1);
    ctx.fillText(text, 0, 0);
    ctx.restore();
  };
  fit(number, 300, 256, 256);
  fit(code, 230, 512, 256);
}

function decalTexture(number: string, code: string): CanvasTexture {
  const canvas = document.createElement("canvas");
  drawDecal(canvas, number, code);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = NoColorSpace;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.magFilter = LinearFilter;
  texture.anisotropy = 8;
  // A canvas doesn't wait for web fonts: draw again once the site's face is in.
  void document.fonts?.load(`italic 700 200px ${decalFont()}`, `${number}${code}`).then(
    () => {
      drawDecal(canvas, number, code);
      texture.needsUpdate = true;
    },
    () => undefined,
  );
  return texture;
}

const FINISH = {
  gloss: { roughness: 0.34, clearcoat: 1, clearcoatRoughness: 0.045 },
  satin: { roughness: 0.42, clearcoat: 0.55, clearcoatRoughness: 0.28 },
  matte: { roughness: 0.5, clearcoat: 0.28, clearcoatRoughness: 0.45 },
} as const;

export function paintMaterial(livery: Livery, number: string, code: string): MeshPhysicalMaterial {
  const uniforms = {
    uPrimary: { value: new Color(livery.primary) },
    uSecondary: { value: new Color(livery.secondary) },
    uAccent: { value: new Color(livery.accent) },
    uInk: { value: new Color(livery.ink) },
    uPattern: { value: PATTERN_INDEX[livery.pattern] },
    uDecal: { value: decalTexture(number, code) },
  };
  const m = new MeshPhysicalMaterial({ ...FINISH[livery.finish], side: DoubleSide });
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    onSurface(
      shader,
      `${LIVERY_UNIFORMS}\n${LIVERY_FUNCTIONS}`,
      /* glsl */ `
        vec4 skin = livery(vCarAt, normalize(vCarNormal));
        carbonAmount = skin.a;
        diffuseColor.rgb = mix(skin.rgb, vec3(${CARBON.r.toFixed(4)}, ${CARBON.g.toFixed(4)}, ${CARBON.b.toFixed(4)}), skin.a);
      `,
    );
  };
  m.customProgramCacheKey = () => "f1-paint";
  m.userData.decal = uniforms.uDecal.value;
  return m;
}

let shared: Partial<Record<MaterialName, Material>> | null = null;
/** Surfaces that look the same on every car, made once and shared by all of them. */
export function sharedMaterials(): Partial<Record<MaterialName, Material>> {
  shared ??= {
    carbon: carbonMaterial(),
    arms: new MeshPhysicalMaterial({ color: 0x34383a, metalness: 0.55, roughness: 0.36, clearcoat: 0.4, clearcoatRoughness: 0.2 }),
    rubber: new MeshStandardMaterial({ color: 0x1b1c1d, roughness: 0.83 }),
    metal: new MeshStandardMaterial({ color: 0xb4b9bb, metalness: 1, roughness: 0.27, side: DoubleSide }),
    satin: new MeshStandardMaterial({ color: 0x4c5153, metalness: 0.9, roughness: 0.42, side: DoubleSide }),
    lamp: new MeshStandardMaterial({ color: 0x5a0508, emissive: 0xff1a1a, emissiveIntensity: 0.35, roughness: 0.3 }),
    exhaust: new MeshStandardMaterial({ color: 0x8d8078, metalness: 1, roughness: 0.4, side: DoubleSide }),
    upholstery: new MeshStandardMaterial({ color: 0x1d2021, roughness: 0.92, side: DoubleSide }),
    screen: new MeshStandardMaterial({ color: 0x050807, emissive: 0x17324a, emissiveIntensity: 0.5, roughness: 0.15 }),
    mirror: new MeshStandardMaterial({ color: 0xffffff, metalness: 1, roughness: 0.03, side: DoubleSide }),
    visor: new MeshPhysicalMaterial({ color: 0x0b0d10, metalness: 0.4, roughness: 0.08, clearcoat: 1, clearcoatRoughness: 0.03, side: DoubleSide }),
    glove: new MeshStandardMaterial({ color: 0x16181b, roughness: 0.85, side: DoubleSide }),
    pu: new MeshStandardMaterial({ color: 0x7c8286, metalness: 0.85, roughness: 0.38, side: DoubleSide }),
    pu_electric: new MeshStandardMaterial({ color: 0xc46a12, metalness: 0.3, roughness: 0.42, side: DoubleSide }),
  };
  for (const m of Object.values(shared)) m.vertexColors = true; // baked occlusion
  return shared;
}

export interface CarMaterials {
  get(name: string): Material;
  setCompound(compound: Compound | null): void;
  dispose(): void;
}

const NO_COMPOUND = "#5b6068";

export function createCarMaterials(livery: Livery, number: string, code: string, compound: Compound | null): CarMaterials {
  const tyre = new MeshStandardMaterial({ color: compound ? COMPOUNDS[compound].color : NO_COMPOUND, roughness: 0.55, side: DoubleSide });
  const own: Partial<Record<MaterialName, Material>> = {
    paint: paintMaterial(livery, number, code),
    compound: tyre,
    trim: new MeshStandardMaterial({ color: livery.accent, roughness: 0.5, side: DoubleSide }),
    helmet: new MeshPhysicalMaterial({ color: livery.accent, roughness: 0.3, clearcoat: 1, clearcoatRoughness: 0.05, side: DoubleSide }),
    suit: new MeshStandardMaterial({ color: livery.primary, roughness: 0.9, side: DoubleSide }),
  };
  for (const m of Object.values(own)) m.vertexColors = true;
  const common = sharedMaterials();
  return {
    get: (name) => own[name as MaterialName] ?? common[name as MaterialName] ?? common.carbon!,
    setCompound(next) {
      tyre.color.set(next ? COMPOUNDS[next].color : NO_COMPOUND);
    },
    dispose() {
      (own.paint!.userData.decal as CanvasTexture).dispose();
      for (const m of Object.values(own)) m.dispose();
    },
  };
}
