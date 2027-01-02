import Link from "@/components/link";
import type { TelemetrySession } from "@f1/contract";
import { cn } from "@f1/ui";

export const SESSION_LABELS: Record<string, string> = {
  R: "Race", Q: "Qualifying", SPRINT: "Sprint", SQ: "Sprint Qualifying",
};
const STATUS_LABELS: Record<string, string> = {
  ready: "Ready", processing: "Processing", pending: "Not processed yet",
  waiting: "Temporarily unavailable", missing: "No lap data", failed: "Unavailable",
};

const sessionBtn = "inline-flex min-h-11 items-center gap-2 rounded-lg px-3.5 text-[15px]";

/** Seasons along the top, then one compact row per race with its sessions as buttons; sessions without laps to come aren't linked. */
export function SessionPicker({
  sessions, season, seasons, opens = "telemetry",
}: { sessions: TelemetrySession[]; season: number; seasons: number[]; opens?: "telemetry" | "replay" }) {
  const link = (s: TelemetrySession) => (opens === "replay" ? `/replay/${s.season}/${s.round}?session=${s.type}` : `/telemetry/${s.season}/${s.round}/${s.type}`);
  const byRound = new Map<number, TelemetrySession[]>();
  for (const s of sessions) byRound.set(s.round, [...(byRound.get(s.round) ?? []), s]);
  const races = [...byRound];
  const waiting = sessions.some((s) => s.telemetry_status === "processing" || s.telemetry_status === "pending");
  return (
    <div className="space-y-5">
      <nav aria-label="Season" className="flex flex-wrap gap-2">
        {seasons.map((y) => (
          <Link
            key={y}
            href={`/${opens}?season=${y}`}
            aria-current={y === season ? "page" : undefined}
            className={cn(
              "condensed inline-flex min-h-11 items-center rounded-lg px-4 text-xl font-bold",
              y === season ? "bg-team text-carbon-50" : "bg-carbon-800 text-carbon-200 hover:text-carbon-50",
            )}
          >
            {y}
          </Link>
        ))}
      </nav>
      {waiting ? (
        <p className="text-[15px] text-carbon-200">
          Sessions marked Processing or Not processed yet are still being prepared. Open one and it fills in once the laps are ready.
        </p>
      ) : null}
      {sessions.some((s) => s.telemetry_status === "missing") ? (
        <p className="text-[15px] text-carbon-200">
          No lap data: OpenF1, where our laps come from, doesn&apos;t have that session in full. We check again once a month, until a year after it.
        </p>
      ) : null}
      {races.length === 0 ? (
        <p className="rounded-[14px] bg-carbon-800 p-6 text-carbon-200">No finished sessions in {season} yet.</p>
      ) : (
        <ol className="rounded-[14px] bg-carbon-800 py-2">
          {races.map(([round, list]) => (
            <li key={round} className="flex flex-col gap-2 border-t border-carbon-950/60 px-4 py-3 first:border-t-0 sm:flex-row sm:items-center sm:gap-4 sm:px-6">
              <h2 className="flex flex-1 items-baseline gap-3 text-[17px] font-semibold">
                <span className="condensed w-9 shrink-0 text-xl font-bold text-carbon-500">R{round}</span>
                {list[0]!.race_name}
              </h2>
              <ul className="flex flex-wrap gap-2 sm:justify-end">
                {list.map((s) => {
                  const label = SESSION_LABELS[s.type] ?? s.type;
                  const status = STATUS_LABELS[s.telemetry_status] ?? s.telemetry_status;
                  const name = `${label}, ${status.toLowerCase()}`;
                  if (s.telemetry_status === "failed" || s.telemetry_status === "missing") {
                    return (
                      <li key={s.type}>
                        <span aria-label={name} className={cn(sessionBtn, "border border-dashed border-carbon-700 text-carbon-500")}>
                          {label} <span className="text-sm">{status}</span>
                        </span>
                      </li>
                    );
                  }
                  const ready = s.telemetry_status === "ready";
                  return (
                    <li key={s.type}>
                      <Link
                        href={link(s)}
                        aria-label={name}
                        className={cn(
                          sessionBtn,
                          ready
                            ? "bg-carbon-700 font-semibold text-carbon-50 hover:bg-carbon-50 hover:text-carbon-950"
                            : "border border-carbon-700 text-carbon-200 hover:text-carbon-50",
                        )}
                      >
                        {ready ? <span aria-hidden="true" className="h-2 w-2 rounded-full bg-timing-green" /> : null}
                        {label}
                        {ready ? null : <span className="text-sm text-carbon-500">{status}</span>}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}


/** A calm empty state for "telemetry is switched off" (api 503) or "none for this session". */
export function TelemetryUnavailable({ title, detail }: { title: string; detail: string }) {
  return (
    <div role="status" className="rounded-[14px] bg-carbon-800 p-6">
      <p className="condensed text-[22px] font-bold">{title}</p>
      <p className="mt-1 text-carbon-200">{detail}</p>
    </div>
  );
}
