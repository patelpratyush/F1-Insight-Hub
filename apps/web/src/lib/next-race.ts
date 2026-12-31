import type { RaceSummary } from "@f1/contract";

type Session = RaceSummary["sessions"][number];

export const isAhead = (s: Session, now: Date) => s.status !== "cancelled" && new Date(s.starts_at) > now;

/** First race with a live or upcoming session; null once the season is over. */
export const upcomingRace = (races: RaceSummary[], now: Date): RaceSummary | null =>
  races.find((r) => r.sessions.some((s) => s.status === "live" || isAhead(s, now))) ?? null;

/** The new season's calendar is out but nothing in it has been run yet. */
export const notStarted = (races: RaceSummary[], now: Date): boolean =>
  races.length > 0 && !races.some((r) => r.sessions.some((s) => s.status === "live" || s.status === "finished" || new Date(s.starts_at) <= now));

/** First race with a live or upcoming session, else the season's last race. */
export function pickNextRace(races: RaceSummary[], now: Date): RaceSummary | null {
  return upcomingRace(races, now) ?? races.at(-1) ?? null;
}
