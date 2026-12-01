"use client";

import { createApiClient, type TelemetryCompare, type TelemetryTrack } from "@f1/contract";
import { Button } from "@f1/ui";
import { useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { REPLAY_SPEEDS, useReplayClock, type ReplaySpeed } from "@/hooks/use-replay-clock";
import { formatLapTime } from "@/lib/format";
import { indexAtValue, resample, valueAt } from "@/lib/track-geometry";
import { DRIVER_COLORS, TrackMap } from "./track-map";

export interface LapRef {
  driver: string;
  lap: number;
}

const RETRY_MS = 15_000;

/** "max_verstappen" -> "VER"; shortcut: guessed from the ref, swap for the driver code once the page loads laps. */
const shortName = (ref: string) => (ref.split("_").at(-1) ?? ref).slice(0, 3).toUpperCase();

type Load =
  | { kind: "loading" }
  | { kind: "processing" }
  | { kind: "disabled" }
  | { kind: "error"; message: string }
  | { kind: "ready"; compare: TelemetryCompare; track: TelemetryTrack };

/** Fetches in the browser: the replay is interactive anyway, and the API's caching headers apply directly. */
export function ReplayView(props: { apiBaseUrl: string; season: number; round: number; session: string; a: LapRef; b: LapRef }) {
  const { apiBaseUrl, season, round, session, a, b } = props;
  const [load, setLoad] = useState<Load>({ kind: "loading" });

  useEffect(() => {
    const api = createApiClient(apiBaseUrl);
    const path = { season, rnd: round, session };
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = async () => {
      try {
        const [c, tr] = await Promise.all([
          api.GET("/v1/telemetry/{season}/{rnd}/{session}/compare", {
            params: { path, query: { a: `${a.driver}:${a.lap}`, b: `${b.driver}:${b.lap}` } },
          }),
          api.GET("/v1/telemetry/{season}/{rnd}/{session}/track", { params: { path, query: { driver: a.driver, lap: a.lap } } }),
        ]);
        if (cancelled) return;
        if (c.response.status === 202 || tr.response.status === 202) {
          setLoad({ kind: "processing" });
          timer = setTimeout(run, RETRY_MS);
        } else if (c.response.status === 503 || tr.response.status === 503) {
          setLoad({ kind: "disabled" });
        } else if (c.data && tr.data && "distance_m" in c.data && "x" in tr.data) {
          setLoad({ kind: "ready", compare: c.data, track: tr.data });
        } else {
          const problem = (c.error ?? tr.error) as { detail?: string; title?: string } | undefined;
          setLoad({ kind: "error", message: problem?.detail ?? problem?.title ?? "Couldn't load these laps." });
        }
      } catch {
        if (!cancelled) setLoad({ kind: "error", message: "Couldn't reach the telemetry service. Try again in a moment." });
      }
    };
    void run();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [apiBaseUrl, season, round, session, a.driver, a.lap, b.driver, b.lap]);

  if (load.kind === "ready") return <ReplayPlayer compare={load.compare} track={load.track} a={a} b={b} />;
  const copy = {
    loading: ["Loading laps", "Fetching telemetry for both laps."],
    processing: ["Telemetry is processing", "This session's telemetry isn't ready yet. This page retries on its own."],
    disabled: ["Telemetry isn't enabled yet", "Lap telemetry isn't switched on for this site yet. Race results and live timing still work."],
    error: ["Couldn't load the replay", load.kind === "error" ? load.message : ""],
  }[load.kind];
  return (
    <div role="status" className="rounded-[var(--radius-card)] border border-carbon-800 bg-carbon-900 px-6 py-12 text-center">
      <p className="font-[var(--font-display)] text-2xl font-bold">{copy[0]}</p>
      <p className="mt-2 text-sm text-carbon-500">{copy[1]}</p>
    </div>
  );
}

export function ReplayPlayer({ compare, track, a, b }: { compare: TelemetryCompare; track: TelemetryTrack; a: LapRef; b: LapRef }) {
  const reduce = useReducedMotion();
  const ta = compare.a.time_s;
  const tb = compare.b.time_s;
  const durationMs = Math.round(Math.max(ta.at(-1) ?? 0, tb.at(-1) ?? 0) * 1000);
  const clock = useReplayClock({ durationMs, speed: 1, startPaused: reduce });
  const { t, playing, speed } = clock;

  // The track comes on lap a's own grid; stretch it onto the compare grid so one index means one place.
  const n = compare.distance_m.length;
  const x = useMemo(() => resample(track.x, n), [track.x, n]);
  const y = useMemo(() => resample(track.y, n), [track.y, n]);

  const sec = t / 1000;
  const ia = indexAtValue(ta, sec);
  const ib = indexAtValue(tb, sec);
  // Gap = how much later the trailing car reaches the leader's current spot (b's time minus a's there).
  const lead = Math.max(ia, ib);
  const gap = valueAt(tb, lead) - valueAt(ta, lead);
  const nameA = shortName(a.driver);
  const nameB = shortName(b.driver);
  const gapText = Math.abs(gap) < 0.0005 ? "Level" : `${gap > 0 ? nameA : nameB} ahead by ${Math.abs(gap).toFixed(3)} s`;

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const tag = (e.target as HTMLElement).tagName;
    if (e.key === " " && tag !== "BUTTON" && tag !== "SELECT") {
      e.preventDefault();
      if (playing) clock.pause();
      else clock.play();
    } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && tag !== "SELECT" && tag !== "INPUT") {
      e.preventDefault();
      clock.seek(t + (e.key === "ArrowRight" ? 1000 : -1000));
    }
  };

  return (
    <div role="group" aria-label="Lap replay" tabIndex={0} onKeyDown={onKeyDown} className="space-y-4 rounded-[var(--radius-card)] outline-none focus-visible:ring-2 focus-visible:ring-team">
      <TrackMap
        x={x}
        y={y}
        colorBy="driver"
        values={compare.delta_s}
        cars={[
          { index: ia, color: DRIVER_COLORS[0], label: nameA },
          { index: ib, color: DRIVER_COLORS[1], label: a.driver === b.driver ? `${nameB}·${b.lap}` : nameB },
        ]}
      />
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={playing ? clock.pause : clock.play} aria-pressed={playing}>
          {playing ? "Pause" : "Play"}
        </Button>
        <label className="flex items-center gap-2 text-sm text-carbon-200">
          Speed
          <select
            value={speed}
            onChange={(e) => clock.setSpeed(Number(e.target.value) as ReplaySpeed)}
            className="rounded-md bg-carbon-800 px-2 py-1"
          >
            {REPLAY_SPEEDS.map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
        </label>
        <span data-testid="replay-time" className="tabular text-sm">
          {formatLapTime(Math.round(t))}
        </span>
        <span data-testid="replay-gap" className="tabular text-sm text-carbon-200">
          {gapText}
        </span>
      </div>
      <input
        type="range"
        aria-label="Replay position"
        min={0}
        max={durationMs}
        step={100}
        value={t}
        onChange={(e) => clock.seek(Number(e.target.value))}
        className="w-full accent-[var(--color-team)]"
      />
      <p className="text-xs text-carbon-500">
        <span style={{ color: DRIVER_COLORS[0] }}>■</span> {nameA} lap {a.lap} vs <span style={{ color: DRIVER_COLORS[1] }}>■</span> {nameB} lap {b.lap} · Track colour shows who gained on each stretch.
        Space plays or pauses, arrow keys jump 1 s.
      </p>
    </div>
  );
}
