"use client";

import { browserApi } from "@/lib/browser-api";
import { useApiReturned } from "@/lib/saved-state";
import { isOutage, isSwitchedOff, NOT_SAVED, openableLaps } from "@/lib/saved-data";
import { type TelemetryCircuit, type TelemetryCompare, type TelemetryCorner, type TelemetryLap, type TelemetryPath, type TelemetryTrack } from "@f1/contract";
import { useCallback, useEffect, useState } from "react";
import { formatRef, type LapRef } from "@/lib/compare-url";

const LAPS_NOT_SAVED = `${NOT_SAVED} Only the quickest laps of some sessions are.`;
const RETRY_MS = 15_000;

/** Everything the 3D view and the corner analysis need beyond the comparison itself. */
export interface Place {
  circuit: TelemetryCircuit;
  a: TelemetryPath;
  b: TelemetryPath | null;
  corners: TelemetryCorner[];
}

export type ReplayLoad =
  | { kind: "loading" | "processing" | "waiting" | "disabled" | "none" }
  | { kind: "error"; message: string }
  | {
      kind: "ready";
      a: LapRef;
      b: LapRef | null;
      compare: TelemetryCompare;
      track: TelemetryTrack;
      /** null while it loads; a string says why this session has no 3D view. */
      place: Place | string | null;
    };

export interface ReplaySource {
  apiBaseUrl: string;
  season: number;
  round: number;
  session: string;
}

/** The two quickest comparable laps by different drivers: what to show when no laps were chosen. */
export function quickestPair(laps: readonly TelemetryLap[]): [LapRef, LapRef | null] | null {
  const best = laps.filter((l) => l.valid && l.lap_time_ms !== null).sort((x, y) => x.lap_time_ms! - y.lap_time_ms!);
  const first = best[0];
  if (!first) return null;
  const second = best.find((l) => l.driver.ref !== first.driver.ref);
  const ref = (l: TelemetryLap): LapRef => ({ driver: l.driver.ref, lap: l.lap_number });
  return [ref(first), second ? ref(second) : null];
}

const problem = (e: unknown) => {
  const p = e as { detail?: unknown; title?: string } | undefined;
  return typeof p?.detail === "string" ? p.detail : p?.title;
};

/** Fetches in the browser: the replay is interactive anyway, and the API's caching headers apply directly. */
export function useReplayData({ apiBaseUrl, season, round, session }: ReplaySource, a: LapRef | null, b: LapRef | null) {
  const [laps, setLaps] = useState<TelemetryLap[] | null>(null);
  /** Only these drivers' quickest laps can be chosen, because the API can't be reached. */
  const [limited, setLimited] = useState(false);
  const [load, setLoad] = useState<ReplayLoad>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => {
    setLoad({ kind: "loading" });
    setAttempt((n) => n + 1);
  }, []);
  const [aKey, bKey] = [a && `${a.driver}:${a.lap}`, b && `${b.driver}:${b.lap}`];

  useEffect(() => {
    const api = browserApi(apiBaseUrl);
    const path = { season, rnd: round, session };
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const show = (next: ReplayLoad) => {
      if (!cancelled) setLoad(next);
    };
    const again = (answer: unknown) => {
      if ((answer as { status?: string } | undefined)?.status === "waiting") return show({ kind: "waiting" }); // for hours
      show({ kind: "processing" });
      if (!cancelled) timer = setTimeout(() => void run(), RETRY_MS);
    };
    /** Offers only laps that can be opened. */
    const offer = (all: TelemetryLap[], response: Response) => {
      if (cancelled) return;
      const open = openableLaps(response);
      setLimited(open !== null);
      setLaps(open ? all.filter((l) => open.includes(formatRef({ driver: l.driver.ref, lap: l.lap_number }))) : all);
    };
    const toRef = (key: string): LapRef => {
      const [driver, lap] = key.split(":") as [string, string];
      return { driver, lap: Number(lap) };
    };

    const run = async () => {
      const list = api.GET("/v1/telemetry/{season}/{rnd}/{session}/laps", { params: { path } }).catch(() => null);
      let pick: [LapRef, LapRef | null];
      try {
        if (aKey) {
          pick = [toRef(aKey), bKey ? toRef(bKey) : null];
          void list.then((r) => {
            if (r?.data && "laps" in r.data) offer(r.data.laps, r.response);
          });
        } else {
          const r = await list;
          if (!r) throw new Error("unreachable");
          if (r.response.status === 202) return again(r.data);
          if (isSwitchedOff(r.response)) return show({ kind: "disabled" });
          if (!r.data || !("laps" in r.data)) return show({ kind: "error", message: isOutage(r.response) ? NOT_SAVED : (problem(r.error) ?? "Couldn't load this session's laps.") });
          offer(r.data.laps, r.response);
          const best = quickestPair(r.data.laps);
          if (!best) return show({ kind: "none" });
          pick = best;
        }
        const [first, second] = pick;
        const ref = (l: LapRef) => `${l.driver}:${l.lap}`;
        const [c, tr] = await Promise.all([
          api.GET("/v1/telemetry/{season}/{rnd}/{session}/compare", { params: { path, query: { a: ref(first), b: ref(second ?? first) } } }),
          api.GET("/v1/telemetry/{season}/{rnd}/{session}/track", { params: { path, query: { driver: first.driver, lap: first.lap } } }),
        ]);
        if (c.response.status === 202 || tr.response.status === 202) return again(c.response.status === 202 ? c.data : tr.data);
        if (isSwitchedOff(c.response) || isSwitchedOff(tr.response)) return show({ kind: "disabled" });
        if (!(c.data && tr.data && "distance_m" in c.data && "x" in tr.data)) {
          return show({ kind: "error", message: isOutage(c.response) || isOutage(tr.response) ? LAPS_NOT_SAVED : (problem(c.error ?? tr.error) ?? "Couldn't load these laps.") });
        }
        const ready = { kind: "ready" as const, a: first, b: second, compare: c.data, track: tr.data };
        show({ ...ready, place: null });

        // The 3D view is extra: if any of this fails the map, clock and charts still work.
        const lapPath = (l: LapRef) => api.GET("/v1/telemetry/{season}/{rnd}/{session}/path", { params: { path, query: l } });
        try {
          const [circuit, pa, pb, corners] = await Promise.all([
            api.GET("/v1/telemetry/{season}/{rnd}/{session}/circuit", { params: { path } }),
            lapPath(first),
            second ? lapPath(second) : null,
            second ? api.GET("/v1/telemetry/{season}/{rnd}/{session}/corners", { params: { path, query: { a: ref(first), b: ref(second) } } }) : null,
          ]);
          if (circuit.data && "step_m" in circuit.data && pa.data && "progress_m" in pa.data) {
            show({
              ...ready,
              place: {
                circuit: circuit.data,
                a: pa.data,
                b: pb?.data && "progress_m" in pb.data ? pb.data : null,
                corners: corners?.data && "corners" in corners.data ? corners.data.corners : [],
              },
            });
          } else {
            show({ ...ready, place: problem(circuit.error ?? pa.error) ?? "This session's circuit couldn't be rebuilt." });
          }
        } catch {
          show({ ...ready, place: "The circuit data couldn't be reached." });
        }
      } catch {
        show({ kind: "error", message: aKey ? LAPS_NOT_SAVED : NOT_SAVED });
      }
    };
    void run();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [apiBaseUrl, season, round, session, aKey, bKey, attempt]);

  useApiReturned(() => {
    if (load.kind === "error") return retry();
    if (!limited) return;
    // Laps on show never change, so a replay goes on undisturbed; only the choice of laps grows.
    void browserApi(apiBaseUrl).GET("/v1/telemetry/{season}/{rnd}/{session}/laps", { params: { path: { season, rnd: round, session } } }).then((r) => {
      if (!r.data || !("laps" in r.data) || openableLaps(r.response)) return;
      setLimited(false);
      setLaps(r.data.laps);
    }).catch(() => undefined);
  });

  return { laps, limited, load, retry };
}
