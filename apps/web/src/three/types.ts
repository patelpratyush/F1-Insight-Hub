/** Contracts shared by every 3D feature. Nothing here imports three.js, so 2D code can use it freely. */

export type Compound = "SOFT" | "MEDIUM" | "HARD" | "INTERMEDIATE" | "WET";
export type LiveryPattern = "keel" | "spear" | "split" | "sweep" | "band";
export type LiveryFinish = "gloss" | "satin" | "matte";

export interface Livery {
  primary: string;
  secondary: string;
  accent: string;
  /** Colour of the number and driver code. */
  ink: string;
  pattern: LiveryPattern;
  finish: LiveryFinish;
}

export type QualityTier = "low" | "medium" | "high" | "ultra";
export type CarDetail = "low" | "mid" | "high";

/**
 * What the car is doing right now. The owner mutates one object per car and the render loop reads it,
 * so React never re-renders for a new telemetry sample. Fields the data source can't supply stay null
 * and the car simply doesn't show them.
 */
export interface CarState {
  /** Metres the wheels have rolled since the lap began; the wheel angle follows from it. */
  rolled_m: number;
  /** Front wheel angle in radians, positive to the left. Estimated from track curvature, never measured. */
  steer_rad: number;
  speed_kph: number | null;
  throttle_pct: number | null;
  /** On or off: the source has no brake pressure. */
  brake: boolean | null;
  gear: number | null;
  rpm: number | null;
  /** Illustrative chassis attitude in radians. */
  pitch_rad: number;
  roll_rad: number;
  /** 0 closed, 1 open. Only driven where the page says so; the telemetry has no flap channel. */
  rear_flap: number;
}

export const restingState = (): CarState => ({
  rolled_m: 0, steer_rad: 0, speed_kph: null, throttle_pct: null, brake: null, gear: null, rpm: null,
  pitch_rad: 0, roll_rad: 0, rear_flap: 0,
});

export const COMPOUNDS: Record<Compound, { label: string; color: string; short: string }> = {
  SOFT: { label: "Soft", color: "#e4002b", short: "S" },
  MEDIUM: { label: "Medium", color: "#ffd12e", short: "M" },
  HARD: { label: "Hard", color: "#f0f0ec", short: "H" },
  INTERMEDIATE: { label: "Intermediate", color: "#43b02a", short: "I" },
  WET: { label: "Wet", color: "#0067ad", short: "W" },
};

/** The timing feed's compound string, or null when it is missing or not one we know. */
export function parseCompound(raw: string | null | undefined): Compound | null {
  const key = raw?.trim().toUpperCase();
  return key !== undefined && key in COMPOUNDS ? (key as Compound) : null;
}
