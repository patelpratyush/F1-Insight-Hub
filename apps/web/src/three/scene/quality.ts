import type { CarDetail, QualityTier } from "../types";

export interface QualitySettings {
  tier: QualityTier;
  maxDpr: number;
  antialias: boolean;
  shadowMap: number; // 0: contact shade only
  detail: CarDetail;
  /** Detail for the second and later cars. */
  otherDetail: CarDetail;
  reflections: boolean;
  /** Metres between circuit cross-sections. */
  circuitStep_m: number;
}

export const QUALITY: Record<QualityTier, QualitySettings> = {
  low: { tier: "low", maxDpr: 1, antialias: false, shadowMap: 0, detail: "low", otherDetail: "low", reflections: false, circuitStep_m: 5 },
  medium: { tier: "medium", maxDpr: 1.5, antialias: true, shadowMap: 1024, detail: "mid", otherDetail: "low", reflections: false, circuitStep_m: 3 },
  high: { tier: "high", maxDpr: 2, antialias: true, shadowMap: 2048, detail: "high", otherDetail: "mid", reflections: true, circuitStep_m: 2.5 },
  ultra: { tier: "ultra", maxDpr: 2.5, antialias: true, shadowMap: 4096, detail: "high", otherDetail: "high", reflections: true, circuitStep_m: 2 },
};
export const TIERS: readonly QualityTier[] = ["low", "medium", "high", "ultra"];

export interface DeviceHints {
  renderer: string;
  cores: number;
  memoryGb: number | null;
  coarsePointer: boolean;
  smallestSide: number;
}

/** A first guess, corrected by measured frame times once the scene is running. Never picks Ultra. */
export function guessTier(d: DeviceHints): QualityTier {
  if (/swiftshader|llvmpipe|software|basic render/i.test(d.renderer)) return "low";
  if (d.coarsePointer && d.smallestSide < 700) return d.cores >= 6 && (d.memoryGb ?? 4) >= 4 ? "medium" : "low";
  if (d.cores <= 2 || (d.memoryGb ?? 8) <= 2) return "low";
  if (d.cores <= 4 || (d.memoryGb ?? 8) <= 4 || d.coarsePointer || /intel(?!.*arc)/i.test(d.renderer)) return "medium";
  return "high";
}

export const nextTierDown = (tier: QualityTier): QualityTier => TIERS[Math.max(0, TIERS.indexOf(tier) - 1)]!;

/**
 * Watches real frame times and says when to lower the resolution or the tier. It needs a sustained
 * slump, not one hitch, and never raises quality by itself, so the picture can't oscillate.
 */
export class FrameWatch {
  private frames = 0;
  private slow = 0;
  private skip = 30; // shader compiles make the first frames meaningless

  constructor(private readonly budget_ms = 1000 / 28, private readonly window = 45) {}

  /** True once when the last window was mostly over budget. */
  sample(dt_ms: number): boolean {
    if (dt_ms > 400) return false; // a hidden tab or a debugger pause
    if (this.skip > 0) {
      this.skip--;
      return false;
    }
    this.frames++;
    if (dt_ms > this.budget_ms) this.slow++;
    if (this.frames < this.window) return false;
    const over = this.slow / this.frames > 0.6;
    this.frames = this.slow = 0;
    if (over) this.skip = 30;
    return over;
  }
}

const KEY = "f1:3d-quality";
const listeners = new Set<() => void>();
export type QualityChoice = QualityTier | "auto";

export function readChoice(): QualityChoice {
  try {
    const raw = localStorage.getItem(KEY);
    return TIERS.includes(raw as QualityTier) ? (raw as QualityTier) : "auto";
  } catch {
    return "auto"; // storage blocked
  }
}

export function writeChoice(choice: QualityChoice): void {
  try {
    if (choice === "auto") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
  } catch {
    /* the choice just isn't remembered */
  }
  for (const l of listeners) l();
}

export function subscribeChoice(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** WebGL2 support and the GPU's name, or null when 3D can't run here. The probe context is released. */
export function probeWebGL(): string | null {
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (!gl) return null;
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    let name = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
    // Safari calls every Mac's graphics "Apple GPU". Only Apple's own chips can read ASTC textures.
    if (/^apple gpu$/i.test(name) && !gl.getExtension("WEBGL_compressed_texture_astc")) name = "Apple GPU without ASTC (Intel Mac)";
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return name;
  } catch {
    return null;
  }
}

export function deviceHints(renderer: string): DeviceHints {
  const nav = navigator as Navigator & { deviceMemory?: number };
  return {
    renderer,
    cores: nav.hardwareConcurrency || 4,
    memoryGb: nav.deviceMemory ?? null,
    coarsePointer: matchMedia("(pointer: coarse)").matches,
    smallestSide: Math.min(screen.width, screen.height),
  };
}
