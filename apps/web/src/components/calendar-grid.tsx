import Link from "@/components/link";
import type { RaceSummary } from "@f1/contract";
import { cn } from "@f1/ui";
import { raceDay } from "@/lib/format";
import { upcomingRace } from "@/lib/next-race";
import { LocalTime } from "./local-time";

const SESSION_NAMES: Record<string, string> = {
  FP1: "Practice 1", FP2: "Practice 2", FP3: "Practice 3", SQ: "Sprint qualifying", SPRINT: "Sprint", Q: "Qualifying", R: "Race",
};

const isSprint = (r: RaceSummary) => r.sessions.some((s) => s.type === "SPRINT");

function SprintBadge() {
  return <span className="rounded bg-timing-yellow/15 px-2 py-0.5 text-sm font-semibold text-timing-yellow">Sprint</span>;
}

export function SessionList({ sessions, className }: { sessions: RaceSummary["sessions"]; className?: string }) {
  return (
    <ul className={cn("grid gap-x-8 text-[15px]", className)}>
      {sessions.map((s) => (
        <li key={s.type} className="flex min-h-11 items-center justify-between gap-3 border-t border-carbon-950/60">
          <span className="font-semibold">{SESSION_NAMES[s.type] ?? s.type}</span>
          <span className="flex items-center gap-3">
            <span className={s.status === "cancelled" ? "text-carbon-500 line-through" : "condensed text-base text-carbon-200"}>
              <LocalTime iso={s.starts_at} />
            </span>
            {s.status === "live" && s.openf1_session_key != null ? (
              <Link href={`/live/${s.openf1_session_key}`} className="inline-flex min-h-11 items-center rounded-md bg-brand px-3 font-bold text-carbon-50 hover:brightness-110">
                Watch live
              </Link>
            ) : s.status === "live" ? (
              <span className="font-bold text-timing-green">Live</span>
            ) : s.status === "cancelled" ? (
              <span className="text-carbon-500">Cancelled</span>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The race still to come, opened up with its weekend schedule. */
function NextRace({ race }: { race: RaceSummary }) {
  return (
    <li className="relative m-2 overflow-hidden rounded-[10px] bg-carbon-700/50 p-5 pl-7 md:p-7 md:pl-10">
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1.5 bg-brand" />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <span className="condensed text-[56px] font-bold leading-[0.85]"><span className="sr-only">Round </span>{race.round}</span>
          <div>
            <p className="flex items-center gap-2">
              <span className="rounded bg-brand px-2 py-0.5 text-sm font-bold text-carbon-50">Next race</span>
              {isSprint(race) ? <SprintBadge /> : null}
            </p>
            <h2 className="display mt-2 text-4xl leading-none md:text-5xl">
              <Link href={`/races/${race.season}/${race.round}`} className="hover:underline">{race.name}</Link>
            </h2>
            {race.circuit ? <p className="mt-1.5 text-carbon-200">{race.circuit.name}, {race.circuit.country}</p> : null}
          </div>
        </div>
        <span className="condensed text-2xl font-semibold">{raceDay(race.race_date)}</span>
      </div>
      {race.sessions.length > 0 ? <SessionList sessions={race.sessions} className="mt-5 md:grid-cols-2" /> : null}
    </li>
  );
}

function RaceRow({ race, done }: { race: RaceSummary; done: boolean }) {
  return (
    <li className="relative grid min-h-14 grid-cols-[40px_1fr_auto] items-center gap-x-4 border-t border-carbon-950/60 px-4 py-2 first:border-t-0 hover:bg-carbon-950/50 md:px-6">
      <span className={`condensed text-right text-[28px] font-bold leading-none ${done ? "text-carbon-500" : ""}`}>
        <span className="sr-only">Round </span>{race.round}
      </span>
      <span className="min-w-0">
        {/* The stretched link makes the whole row clickable while its name stays just the race. */}
        <Link href={`/races/${race.season}/${race.round}`} className={`block truncate text-[17px] font-semibold after:absolute after:inset-0 ${done ? "text-carbon-200" : ""}`}>
          {race.name}
        </Link>
        {race.circuit ? <span className="block truncate text-sm text-carbon-500">{race.circuit.locality}, {race.circuit.country}</span> : null}
      </span>
      <span className="flex items-center gap-3">
        {isSprint(race) ? <SprintBadge /> : null}
        <span className={`condensed min-w-[4.5rem] text-right text-lg ${done ? "text-carbon-500" : "text-carbon-200"}`}>
          {raceDay(race.race_date)}{done ? <span className="sr-only">, finished</span> : null}
        </span>
      </span>
    </li>
  );
}

/** The season as compact timing rows; finished rounds go quiet and the next one opens up. */
export function CalendarGrid({ races, now }: { races: RaceSummary[]; now: Date }) {
  if (races.length === 0) return <p className="text-carbon-500">No races scheduled yet.</p>;
  const next = upcomingRace(races, now);
  const nextIdx = next ? races.indexOf(next) : races.length;
  return (
    <ol className="overflow-hidden rounded-[14px] bg-carbon-800 py-1 tabular-nums">
      {races.map((r, i) => (r === next ? <NextRace key={r.round} race={r} /> : <RaceRow key={r.round} race={r} done={i < nextIdx} />))}
    </ol>
  );
}
