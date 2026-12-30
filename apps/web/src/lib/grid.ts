import type { components } from "@f1/contract";
import { NEUTRAL } from "./home";

/** One driver as the 3D views need them. Plain data, so server pages can pass it to client scenes. */
export interface GridDriver {
  ref: string;
  code: string;
  name: string;
  number: number | null;
  teamRef: string;
  teamName: string;
  color: string;
}

type Standing = Pick<components["schemas"]["DriverStandingOut"], "driver" | "team">;

// A champion may swap their own number for 1, and the driver list only holds today's number.
const RACED_AS: Record<string, (season: number) => number | null> = {
  max_verstappen: (s) => (s <= 2021 ? 33 : s <= 2025 ? 1 : null),
  norris: (s) => (s <= 2025 ? 4 : null),
};

/** The number a driver raced with that season. `current` is what the driver list says today. */
export const raceNumber = (ref: string, season: number | null, current: number | null): number | null =>
  (season === null ? null : RACED_AS[ref]?.(season)) ?? current;

export function gridDriver(row: Standing, colors: Record<string, string>, season: number | null = null): GridDriver {
  return {
    ref: row.driver.ref,
    code: row.driver.code ?? row.driver.family_name.slice(0, 3).toUpperCase(),
    name: `${row.driver.given_name} ${row.driver.family_name}`,
    number: raceNumber(row.driver.ref, season, row.driver.number),
    teamRef: row.team.ref,
    teamName: row.team.name,
    color: colors[row.team.ref] ?? NEUTRAL,
  };
}

/** Drivers grouped by team, teams in championship order of their best driver. */
export function byTeam(drivers: GridDriver[]): { ref: string; name: string; color: string; drivers: GridDriver[] }[] {
  const teams = new Map<string, { ref: string; name: string; color: string; drivers: GridDriver[] }>();
  for (const d of drivers) {
    const team = teams.get(d.teamRef) ?? { ref: d.teamRef, name: d.teamName, color: d.color, drivers: [] };
    team.drivers.push(d);
    teams.set(d.teamRef, team);
  }
  return [...teams.values()];
}
