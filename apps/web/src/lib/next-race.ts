import type { RaceSummary } from "@f1/contract";

type Session = RaceSummary["sessions"][number];

export const isAhead = (s: Session, now: Date) => s.status !== "cancelled" && new Date(s.starts_at) > now;

const LONGEST_MS = 3 * 3_600_000;

/** Under way, as far as the clock says. The status alone can't: a job sets it, and the jobs run hours apart. */
export const isOn = (s: Session, now: Date) =>
  s.status === "live" || (s.status === "scheduled" && new Date(s.starts_at) <= now && now.getTime() - Date.parse(s.starts_at) < LONGEST_MS);

/** First race with a live or upcoming session; null once the season is over. */
export const upcomingRace = (races: RaceSummary[], now: Date): RaceSummary | null =>
  races.find((r) => r.sessions.some((s) => isOn(s, now) || isAhead(s, now))) ?? null;

/** Every race has been run and the standings count the last one. Before that nobody is champion yet. */
export const seasonOver = (races: RaceSummary[], standingsRound: number | undefined, now: Date): boolean => {
  // A race without known sessions still counts: it may be the one that decides.
  const last = races.filter((r) => !r.sessions.some((s) => s.type === "R" && s.status === "cancelled")).at(-1);
  return last !== undefined && upcomingRace(races, now) === null && standingsRound !== undefined && standingsRound >= last.round;
};

/** The new season's calendar is out but nothing in it has been run yet. */
export const notStarted = (races: RaceSummary[], now: Date): boolean =>
  races.length > 0 && !races.some((r) => r.sessions.some((s) => s.status === "live" || s.status === "finished" || new Date(s.starts_at) <= now));

/** First race with a live or upcoming session, else the season's last race. */
export function pickNextRace(races: RaceSummary[], now: Date): RaceSummary | null {
  return upcomingRace(races, now) ?? races.at(-1) ?? null;
}
