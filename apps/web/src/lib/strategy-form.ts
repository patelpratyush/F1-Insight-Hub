import type { components } from "@f1/contract";

export type StintValue = components["schemas"]["StintIn"];
export type Compound = StintValue["compound"];
export type StrategyValue = components["schemas"]["StrategyIn"];
export interface FieldError {
  code: string;
  message: string;
}
export interface FormErrors {
  form?: FieldError;
  /** Keyed by strategy index in the request, like the api's `strategy` problem member. */
  strategies: Record<number, FieldError>;
}

export const COMPOUNDS: Compound[] = ["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"];
const DRY = new Set<Compound>(["SOFT", "MEDIUM", "HARD"]);
// Same limits as f1_core.strategy.rules and f1_api.services.strategy; the server stays the authority.
export const MAX_STOPS = 5;
export const MAX_STRATEGIES = 6;
const MAX_SIMULATIONS = 60_000;

function strategyError(s: StrategyValue, totalLaps: number, wet: boolean): FieldError | undefined {
  const name = s.name.trim();
  if (name.length < 1 || s.name.length > 40) return { code: "INVALID_NAME", message: "Name must be 1 to 40 characters." };
  const empty = s.stints.findIndex((x) => x.laps < 1);
  if (empty >= 0) {
    return { code: "EMPTY_STINT", message: `Stint ${empty + 1} must be at least one lap (no pit stop on lap 0 or on the last lap).` };
  }
  const stops = s.stints.length - 1;
  if (stops > MAX_STOPS) return { code: "TOO_MANY_STOPS", message: `${stops} pit stops; at most ${MAX_STOPS} allowed.` };
  const laps = s.stints.reduce((t, x) => t + x.laps, 0);
  if (laps !== totalLaps) {
    return { code: "LAP_COUNT_MISMATCH", message: `Stints cover ${laps} laps but the race is ${totalLaps} laps.` };
  }
  if (!wet && new Set(s.stints.map((x) => x.compound).filter((c) => DRY.has(c))).size < 2) {
    return { code: "NEEDS_TWO_COMPOUNDS", message: "A dry race must use at least two different dry compounds." };
  }
  return undefined;
}

/** Instant field-level feedback mirroring the api's 422 rules, in the api's order. */
export function validateStrategyForm(values: { strategies: StrategyValue[]; n: number }, totalLaps: number, wet: boolean): FormErrors {
  const errors: FormErrors = { strategies: {} };
  if (!Number.isInteger(totalLaps) || totalLaps < 20 || totalLaps > 80) {
    errors.form = { code: "INVALID_TOTAL_LAPS", message: "Race length must be 20 to 80 laps." };
  } else if (values.strategies.length < 1 || values.strategies.length > MAX_STRATEGIES) {
    errors.form = { code: "INVALID_STRATEGY_COUNT", message: `Compare 1 to ${MAX_STRATEGIES} strategies.` };
  } else if (values.n * values.strategies.length > MAX_SIMULATIONS) {
    const total = values.n * values.strategies.length;
    errors.form = { code: "TOO_MANY_SIMULATIONS", message: `${total} simulations requested; at most ${MAX_SIMULATIONS} (n x strategies).` };
  }
  values.strategies.forEach((s, i) => {
    const e = strategyError(s, totalLaps, wet);
    if (e) errors.strategies[i] = e;
  });
  return errors;
}

/** Moves the pit stop after stint `i` by `delta` laps; both neighbouring stints keep at least one lap. */
export function moveBoundary(stints: StintValue[], i: number, delta: number): StintValue[] {
  const a = stints[i];
  const b = stints[i + 1];
  if (!a || !b) return stints;
  const d = Math.max(1 - a.laps, Math.min(b.laps - 1, delta));
  return stints.map((x, j) => (j === i ? { ...x, laps: x.laps + d } : j === i + 1 ? { ...x, laps: x.laps - d } : x));
}
