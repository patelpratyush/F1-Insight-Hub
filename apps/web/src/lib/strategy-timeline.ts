import type { components } from "@f1/contract";
import type { Compound, StintValue, StrategyValue } from "./strategy-form";
import { MAX_STOPS } from "./strategy-form";
import { parseCompound } from "@/three/types";

/** One colour per strategy, in order. Checked for colour-blind separation and contrast on the panels. */
export const SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#9887ef"] as const;

type Timeline = components["schemas"]["TimelineOut"];

/** The tyres on the car during a lap (1 is the first). */
export function compoundAt(stints: readonly StintValue[], lap: number): Compound {
  let end = 0;
  for (const s of stints) {
    end += s.laps;
    if (lap <= end) return s.compound;
  }
  return stints.at(-1)!.compound;
}

/** Seconds behind `reference` at the end of each lap; negative is ahead. */
export const gapTo = (s: Timeline, reference: Timeline): number[] => s.cumulative_s.map((t, i) => t - (reference.cumulative_s[i] ?? t));

export const nextStop = <T extends { lap: number }>(stops: readonly T[], lap: number): T | undefined => stops.find((s) => s.lap >= lap);

type RaceStrategy = components["schemas"]["RaceStrategy"];

/** Strategies really used in a race that the simulator can run: the whole distance on known tyres. */
export function realStrategies(race: RaceStrategy): { driver: string; strategy: StrategyValue }[] {
  return race.drivers.flatMap((d) => {
    const stints = d.stints.map((s) => ({ compound: parseCompound(s.compound), laps: s.laps }));
    const complete = stints.length > 0 && stints.length <= MAX_STOPS + 1 && stints.reduce((n, s) => n + s.laps, 0) === race.total_laps;
    if (!complete || !stints.every((s): s is StintValue => s.compound !== null)) return [];
    const name = d.driver.family_name;
    return [{ driver: name, strategy: { name: `${name}'s race`, stints } }];
  });
}
