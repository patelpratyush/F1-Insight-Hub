import type { Livery } from "../types";

/**
 * Original schemes that only borrow each team's colours. No sponsor marks, no copies of real cars.
 * The primary colour always comes from the caller (the API's team colour), so a new team or a new
 * season works without an entry here: it falls through to `derive`.
 */
type Scheme = Omit<Livery, "primary"> & { primary?: string };

const SCHEMES: Record<string, Scheme> = {
  mclaren: { secondary: "#1b1d22", accent: "#36b7e8", ink: "#14161a", pattern: "sweep", finish: "gloss" },
  red_bull: { primary: "#14285a", secondary: "#c4122f", accent: "#f5b51b", ink: "#ffffff", pattern: "spear", finish: "matte" },
  ferrari: { primary: "#cf0a1e", secondary: "#f3f1ec", accent: "#f7d417", ink: "#ffffff", pattern: "band", finish: "satin" },
  mercedes: { primary: "#a9b2b6", secondary: "#101315", accent: "#16d9bd", ink: "#0c0e10", pattern: "split", finish: "gloss" },
  aston_martin: { primary: "#0b5a48", secondary: "#0a2f29", accent: "#c6e022", ink: "#ffffff", pattern: "keel", finish: "satin" },
  alpine: { primary: "#0a6fc2", secondary: "#f08fc2", accent: "#f4f5f7", ink: "#ffffff", pattern: "split", finish: "gloss" },
  williams: { primary: "#0b3fae", secondary: "#071a45", accent: "#64c4ff", ink: "#ffffff", pattern: "sweep", finish: "gloss" },
  rb: { primary: "#e9ebf0", secondary: "#1f45c9", accent: "#e1233c", ink: "#1b2f86", pattern: "spear", finish: "gloss" },
  sauber: { primary: "#23b83a", secondary: "#0e1310", accent: "#e8f5ea", ink: "#0b0f0c", pattern: "split", finish: "gloss" },
  haas: { primary: "#e6e7e8", secondary: "#17191b", accent: "#d8152c", ink: "#17191b", pattern: "spear", finish: "satin" },
  audi: { primary: "#8f959b", secondary: "#131517", accent: "#f50537", ink: "#ffffff", pattern: "band", finish: "satin" },
  cadillac: { primary: "#ecebe6", secondary: "#15171a", accent: "#c8a45d", ink: "#15171a", pattern: "split", finish: "gloss" },
};

const HEX = /^#[0-9a-f]{6}$/i;
const channels = (hex: string): [number, number, number] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];

/** WCAG relative luminance, 0 (black) to 1 (white). */
export function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function mix(a: string, b: string, t: number): string {
  const [x, y] = [channels(a), channels(b)];
  return `#${x.map((v, i) => Math.round(v + (y[i]! - v) * t).toString(16).padStart(2, "0")).join("")}`;
}

function derive(primary: string): Livery {
  const light = luminance(primary) > 0.35;
  return {
    primary,
    secondary: mix(primary, "#0d0f12", 0.82),
    accent: light ? "#16181c" : "#f4f5f7",
    ink: light ? "#121417" : "#ffffff",
    pattern: "keel",
    finish: "gloss",
  };
}

export const NEUTRAL_TEAM_COLOR = "#a6abb6";

/** A livery for a constructor. `teamColor` is the API's colour; anything malformed becomes neutral grey. */
export function liveryFor(teamRef: string | null | undefined, teamColor?: string | null): Livery {
  const primary = teamColor && HEX.test(teamColor) ? teamColor : NEUTRAL_TEAM_COLOR;
  const scheme = teamRef ? SCHEMES[teamRef] : undefined;
  return scheme ? { ...scheme, primary: scheme.primary ?? primary } : derive(primary);
}

/** The same car in a second scheme, so two cars from one team can be told apart. */
export function contrastLivery(livery: Livery): Livery {
  return { ...livery, primary: livery.secondary, secondary: livery.primary, ink: luminance(livery.secondary) > 0.35 ? "#121417" : "#ffffff" };
}
