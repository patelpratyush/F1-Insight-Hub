import type { components, RaceSummary } from "@f1/contract";

export type DriverStanding = components["schemas"]["DriverStandingOut"];
export const NEUTRAL = "#8B909C";

export type TowerRow = { pos: number; code: string; name: string; team: string; color: string; gap: string; ref: string };

/** Timing-tower rows: the leader shows points, everyone else the gap to the leader. */
export function towerRows(rows: DriverStanding[], colors: Record<string, string>, n: number): TowerRow[] {
  const lead = rows[0]?.points ?? 0;
  return rows.slice(0, n).map((r, i) => ({
    pos: i + 1,
    code: r.driver.code ?? r.driver.family_name.slice(0, 3).toUpperCase(),
    name: `${r.driver.given_name} ${r.driver.family_name}`,
    team: r.team.name,
    color: colors[r.team.ref] ?? NEUTRAL,
    gap: i === 0 ? `${r.points} pts` : `+${lead - r.points}`,
    ref: r.driver.ref,
  }));
}

export function seasonStats(races: RaceSummary[], rows: DriverStanding[], now: Date) {
  const run = races.filter((r) => new Date(`${r.race_date}T23:59:59Z`) <= now);
  return {
    racesRun: run.length,
    winners: rows.filter((r) => r.wins > 0).length,
    sprints: run.filter((r) => r.sessions.some((s) => s.type === "SPRINT")).length,
  };
}

export function barWidth(points: number, leader: number): string {
  return `${leader > 0 ? Math.max(1, Math.round((points / leader) * 100)) : 1}%`;
}

/** Standings gap column: the leader reads "Leader", everyone else "+N" points behind. */
export function gapToLeader(points: number, lead: number): string {
  return points >= lead ? "Leader" : `+${lead - points}`;
}
