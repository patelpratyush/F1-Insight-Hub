export function formatLapTime(ms: number | null): string {
  if (ms === null) return "—";
  const minutes = Math.floor(ms / 60000);
  const seconds = Math.floor((ms % 60000) / 1000);
  const millis = ms % 1000;
  const s = String(seconds).padStart(minutes > 0 ? 2 : 1, "0");
  return `${minutes > 0 ? `${minutes}:` : ""}${s}.${String(millis).padStart(3, "0")}`;
}

/** Gaps arrive as strings from the API ("+1 LAP", "+12.346"); never parse them to numbers. */
export const formatGap = (v: string | null): string => (v === null || v === "" ? "—" : v);

/** The API returns UTC; render in the viewer's (or a given) time zone. */
export function formatLocalDateTime(iso: string, locale?: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone,
    hourCycle: "h23",
  }).format(new Date(iso));
}

/** "3 h ago" style; future instants (clock skew) read as "just now". */
export function formatRelativeTime(iso: string, now: Date = new Date()): string {
  const minutes = Math.floor((now.getTime() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} h ago`;
  return `${Math.floor(minutes / 1440)} d ago`;
}

const dayFmt = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });

/** A race date ("2026-03-08") as "Sun 8 Mar"; read as UTC so the day never shifts. */
export const raceDay = (date: string): string => dayFmt.format(new Date(`${date}T00:00:00Z`)).replace(",", "");

/** Total race time: h:mm:ss.sss past the hour, lap-time style below it. */
export function formatRaceTime(ms: number): string {
  const h = Math.floor(ms / 3_600_000);
  if (h === 0) return formatLapTime(ms);
  const m = Math.floor((ms % 3_600_000) / 60000);
  return `${h}:${String(m).padStart(2, "0")}:${formatLapTime(ms % 60000).padStart(6, "0")}`;
}

/** Timing-tower gap column: winner's time, +seconds to the winner, else the status ("+1 Lap", "Retired"). */
export function resultGap(r: { position: number | null; time_ms: number | null; status: string }, leaderMs: number | null): string {
  if (r.position === null || r.time_ms === null) return r.status;
  if (leaderMs === null || r.time_ms <= leaderMs) return formatRaceTime(r.time_ms);
  return `+${((r.time_ms - leaderMs) / 1000).toFixed(3)}`;
}

const TAG_NAMES: Record<string, string> = { mclaren: "McLaren", rb: "RB" };

/** News tag refs to readable names: "red_bull" -> "Red Bull". */
export const tagLabel = (ref: string): string =>
  TAG_NAMES[ref] ?? ref.split("_").filter(Boolean).map((w) => w[0]!.toUpperCase() + w.slice(1)).join(" ");
