"use client";

import { useMemo, type ReactNode } from "react";
import { cn } from "@f1/ui";
import type { TelemetryCompare } from "@f1/contract";
import { useClockStatus, useClockTime, REPLAY_SPEEDS, type ReplaySpeed } from "@/hooks/use-replay-clock";
import type { Loop, ReplayClock } from "@/lib/replay-clock";
import { indexAtValue } from "@/lib/track-geometry";
import type { GapAt } from "@/three/replay/lap-data";
import { clockText, gapText } from "./model";

const icon = "grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-carbon-700 text-carbon-50 hover:bg-carbon-500/40 disabled:opacity-40";
const Glyph = ({ d }: { d: string }) => (
  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d={d} /></svg>
);

export interface Segment extends Loop {
  id: string;
}

export function Transport({ clock, compare, gapAt, labels, segments, extra }: {
  clock: ReplayClock;
  compare: TelemetryCompare;
  gapAt: GapAt;
  labels: [string, string | null];
  /** Stretches of lap A that can be repeated. Sectors come first and double as skip points. */
  segments: Segment[];
  extra?: ReactNode;
}) {
  const { playing, speed, loop } = useClockStatus(clock);
  const stops = useMemo(() => [0, ...segments.filter((s) => s.id.startsWith("sector") && s.start > 0).map((s) => s.start), clock.duration], [segments, clock]);
  const step = (by: 1 | -1) => {
    clock.pause();
    const times = compare.a.time_s;
    const at = indexAtValue(times, clock.t / 1000 + by * 1e-4);
    const next = by > 0 ? Math.floor(at) + 1 : Math.ceil(at) - 1;
    clock.seek((times[Math.max(0, Math.min(times.length - 1, next))] ?? 0) * 1000);
  };
  const skip = (by: 1 | -1) => {
    const next = by > 0 ? stops.find((s) => s > clock.t + 20) : stops.findLast((s) => s < clock.t - 400);
    clock.seek(next ?? (by > 0 ? clock.duration : 0));
  };
  return (
    <div className="space-y-3">
      <Scrubber clock={clock} stops={stops.slice(1, -1)} />
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={icon} aria-label="Start again" onClick={() => clock.seek(loop?.start ?? 0)}><Glyph d="M6 5h2.5v14H6zM20 5v14L9.5 12z" /></button>
        <button type="button" className={icon} aria-label="Previous sector" onClick={() => skip(-1)}><Glyph d="M12 5v14L2 12zM22 5v14L12 12z" /></button>
        <button type="button" className={cn(icon, "hidden sm:grid")} aria-label="Previous sample" onClick={() => step(-1)}><Glyph d="M8 12 17 5v14zM5 5h2v14H5z" /></button>
        <button type="button" onClick={clock.toggle} className="flex h-11 min-w-28 items-center justify-center gap-2 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950 hover:bg-white">
          <Glyph d={playing ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M7 4.5v15L20 12z"} />
          {playing ? "Pause" : "Play"}
        </button>
        <button type="button" className={cn(icon, "hidden sm:grid")} aria-label="Next sample" onClick={() => step(1)}><Glyph d="M16 12 7 5v14zM17 5h2v14h-2z" /></button>
        <button type="button" className={icon} aria-label="Next sector" onClick={() => skip(1)}><Glyph d="M2 5v14l10-7zM12 5v14l10-7z" /></button>
        <Choice label="Speed" value={String(speed)} onChange={(v) => clock.setSpeed(Number(v) as ReplaySpeed)}>
          {REPLAY_SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
        </Choice>
        <Choice
          label="Repeat"
          value={segments.find((s) => s.label === loop?.label)?.id ?? (loop ? "other" : "")}
          onChange={(v) => clock.setLoop(segments.find((s) => s.id === v) ?? null)}
        >
          <option value="">Off</option>
          {segments.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </Choice>
        <Readout clock={clock} gapAt={gapAt} labels={labels} />
        <div className="ml-auto flex flex-wrap items-center gap-2">{extra}</div>
      </div>
    </div>
  );
}

export function Choice({ label, value, onChange, children, hideLabel = false }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode; hideLabel?: boolean }) {
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm text-carbon-200">
      <span className={hideLabel ? "sr-only" : undefined}>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="min-h-11 min-w-0 max-w-56 rounded-lg bg-carbon-700 px-3 text-[15px] text-carbon-50">
        {children}
      </select>
    </label>
  );
}

/** The two leaves that do follow the clock through React. Both are a few elements. */
function Readout({ clock, gapAt, labels }: { clock: ReplayClock; gapAt: GapAt; labels: [string, string | null] }) {
  const t = useClockTime(clock);
  return (
    <p className="tabular flex flex-wrap items-baseline gap-x-3 px-1 text-[15px]">
      <span data-testid="replay-time" className="condensed min-w-[4.6rem] text-xl font-bold">{clockText(t)}</span>
      {labels[1] ? <span data-testid="replay-gap" className="text-carbon-200">{gapText(gapAt, t, labels[0], labels[1])}</span> : null}
    </p>
  );
}

function Scrubber({ clock, stops }: { clock: ReplayClock; stops: number[] }) {
  const t = useClockTime(clock);
  const { loop } = useClockStatus(clock);
  const pct = (ms: number) => `${(ms / Math.max(1, clock.duration)) * 100}%`;
  return (
    <div className="relative flex h-11 items-center">
      {loop ? <span aria-hidden="true" className="absolute h-3 rounded-sm bg-timing-yellow/35" style={{ left: pct(loop.start), width: pct(loop.end - loop.start) }} /> : null}
      {stops.map((s) => <span key={s} aria-hidden="true" className="absolute h-4 w-0.5 bg-timing-yellow" style={{ left: pct(s) }} />)}
      <input
        type="range" aria-label="Replay position" aria-valuetext={`${clockText(t)} of ${clockText(clock.duration)}`}
        min={0} max={clock.duration} step={10} value={t} onChange={(e) => clock.seek(Number(e.target.value))}
        className="relative w-full cursor-pointer accent-carbon-50"
      />
    </div>
  );
}
