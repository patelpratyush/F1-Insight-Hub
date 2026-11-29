import Link from "next/link";
import type { TelemetrySession } from "@f1/contract";
import { cn } from "@f1/ui";

export const SESSION_LABELS: Record<string, string> = {
  R: "Race", Q: "Qualifying", SPRINT: "Sprint", SQ: "Sprint Qualifying",
};
const STATUS_LABELS: Record<string, string> = {
  ready: "Ready", processing: "Processing", pending: "Not processed yet", failed: "Unavailable",
};

/** Seasons along the top, then each race's finished sessions; failed sessions aren't linked. */
export function SessionPicker({
  sessions, season, seasons,
}: { sessions: TelemetrySession[]; season: number; seasons: number[] }) {
  const byRound = new Map<number, TelemetrySession[]>();
  for (const s of sessions) byRound.set(s.round, [...(byRound.get(s.round) ?? []), s]);
  const races = [...byRound];
  return (
    <div className="space-y-4">
      <nav aria-label="Season" className="flex flex-wrap gap-2">
        {seasons.map((y) => (
          <Link
            key={y}
            href={`/telemetry?season=${y}`}
            aria-current={y === season ? "page" : undefined}
            className={cn("rounded px-3 py-1 text-sm", y === season ? "bg-team text-white" : "bg-carbon-800 text-carbon-200 hover:text-white")}
          >
            {y}
          </Link>
        ))}
      </nav>
      {races.length === 0 ? (
        <p className="text-carbon-500">No finished sessions in {season} yet.</p>
      ) : (
        <ul className="space-y-3">
          {races.map(([round, list]) => (
            <li key={round} className="border-t border-carbon-800 pt-3">
              <h2 className="font-bold">
                <span className="tabular text-carbon-500">R{round}</span> {list[0]!.race_name}
              </h2>
              <ul className="mt-1 flex flex-wrap gap-2">
                {list.map((s) => {
                  const label = SESSION_LABELS[s.type] ?? s.type;
                  const status = STATUS_LABELS[s.telemetry_status] ?? s.telemetry_status;
                  return (
                    <li key={s.type}>
                      {s.telemetry_status === "failed" ? (
                        <span className="block rounded bg-carbon-900 px-3 py-1 text-sm text-carbon-500">{label} · {status}</span>
                      ) : (
                        <Link
                          href={`/telemetry/${s.season}/${s.round}/${s.type}`}
                          className="block rounded bg-carbon-800 px-3 py-1 text-sm hover:bg-carbon-700"
                        >
                          {label} <span className="text-carbon-500">· {status}</span>
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export const FIRST_TELEMETRY_SEASON = 2023;

/** A calm empty state for "telemetry is switched off" (api 503) or "none for this session". */
export function TelemetryUnavailable({ title, detail }: { title: string; detail: string }) {
  return (
    <div role="status" className="rounded-[var(--radius-card)] border border-carbon-700 p-5">
      <p className="font-bold">{title}</p>
      <p className="text-sm text-carbon-500">{detail}</p>
    </div>
  );
}
