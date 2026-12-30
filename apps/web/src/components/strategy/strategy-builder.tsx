"use client";

import type { components } from "@f1/contract";
import { Button, cn, compoundClass } from "@f1/ui";
import { type KeyboardEvent, type PointerEvent, useMemo, useRef, useState } from "react";
import { browserApi } from "@/lib/browser-api";
import { loadStrategyModel, localSimulation, type LocalSimulation } from "@/lib/strategy-model";
import { realStrategies } from "@/lib/strategy-timeline";
import { MAX_STOPS, MAX_STRATEGIES, moveBoundary, validateStrategyForm, type FieldError, type StintValue, type StrategyValue } from "@/lib/strategy-form";
import { isOutage } from "@/lib/saved-data";
import { CompoundPicker } from "./compound-picker";
import { ExplanationCard } from "./explanation-card";
import { RaceTimeline } from "./race-timeline";
import { ResultChart } from "./result-chart";

type Simulation = components["schemas"]["SimulationOut"];
type Track = components["schemas"]["TrackDefaultsOut"];
type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  /** `local`: worked out here, because the service couldn't be reached. */
  | { kind: "ready"; result: Simulation | LocalSimulation; local: boolean }
  | { kind: "error"; message: string; strategy?: number };

const N = 5000;
const panel = "rounded-[14px] bg-carbon-800 p-5 md:p-6";
const label = "block text-[15px] text-carbon-200";
const range = "h-11 w-full cursor-pointer accent-brand";
const secondary = "min-h-11 bg-carbon-700 px-4 text-[15px] hover:bg-carbon-700/70";
const oneStop = (name: string, total: number): StrategyValue => {
  const first = Math.floor(total * 0.45);
  return { name, stints: [{ compound: "MEDIUM", laps: first }, { compound: "HARD", laps: total - first }] };
};
/** A new strategy starts out different from the first, so there is something to compare. */
const anotherPlan = (n: number, total: number): StrategyValue => {
  if (n % 2 === 1) return oneStop(`Plan ${n}`, total);
  const first = Math.round(total * 0.33);
  return { name: `Plan ${n}`, stints: [{ compound: "SOFT", laps: first }, { compound: "HARD", laps: total - first }] };
};
const sum = (stints: StintValue[]) => stints.reduce((t, x) => t + x.laps, 0);
const fitTo = (s: StrategyValue, laps: number): StrategyValue => ({
  ...s, stints: s.stints.map((x, j) => (j === s.stints.length - 1 ? { ...x, laps: Math.max(1, x.laps + laps - sum(s.stints)) } : x)),
});

export interface RaceChoice {
  season: number;
  round: number;
  name: string;
}

/** Builds up to six strategies, validates them instantly, and runs the api's Monte Carlo comparison. */
export function StrategyBuilder({ apiBaseUrl, races = [] }: { apiBaseUrl: string; races?: RaceChoice[] }) {
  const api = useMemo(() => browserApi(apiBaseUrl), [apiBaseUrl]);
  const [totalLaps, setTotalLaps] = useState(57);
  const [pitLoss, setPitLoss] = useState(22);
  const [safetyCar, setSafetyCar] = useState(0.3);
  const [wet, setWet] = useState(false);
  const [wear, setWear] = useState(1);
  const [fuel, setFuel] = useState(0.03);
  const [race, setRace] = useState<RaceChoice | null>(null);
  const [track, setTrack] = useState<Track | null>(null);
  const [real, setReal] = useState<ReturnType<typeof realStrategies>>([]);
  const [strategies, setStrategies] = useState<StrategyValue[]>([oneStop("One-stop", 57)]);
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const errors = validateStrategyForm({ strategies, n: N }, totalLaps, wet);
  const invalid = errors.form !== undefined || Object.keys(errors.strategies).length > 0;

  const edit = (next: StrategyValue[]) => {
    setStrategies(next);
    if (status.kind === "error") setStatus({ kind: "idle" });
  };
  const editOne = (i: number, f: (s: StrategyValue) => StrategyValue) => edit(strategies.map((s, j) => (j === i ? f(s) : s)));

  const changeTotal = (n: number) => {
    setTotalLaps(n);
    // The last stint absorbs the change so every bar still covers the race.
    if (Number.isInteger(n) && n >= 20 && n <= 80) {
      setStrategies((now) => now.map((s) => fitTo(s, n))); // may run after a wait: keep edits made meanwhile
      if (status.kind === "error") setStatus({ kind: "idle" });
    }
  };

  const asked = useRef(0);
  const pickRace = async (next: RaceChoice | null) => {
    const ask = ++asked.current;
    setRace(next);
    setTrack(null);
    setReal([]);
    if (!next) return;
    const params = { path: { season: next.season, round: next.round } };
    const [defaults, history] = await Promise.all([
      api.GET("/v1/strategy/tracks/{season}/{round}", { params }).catch(() => null),
      api.GET("/v1/races/{season}/{round}/strategy", { params }).catch(() => null),
    ]);
    if (ask !== asked.current) return; // another circuit was picked while this one loaded
    setTrack(defaults?.data ?? null);
    if (defaults?.data?.laps) changeTotal(defaults.data.laps);
    if (defaults?.data?.pit_loss) setPitLoss(Math.round(defaults.data.pit_loss.median_s * 2) / 2); // the slider's steps
    setReal(history?.data ? realStrategies(history.data) : []);
  };

  const assumptions = {
    season: race?.season ?? null, round: race?.round ?? null, total_laps: totalLaps, pit_loss_s: pitLoss, safety_car_probability: safetyCar, wet,
    tyre_wear: wear, fuel_effect_s: fuel, strategies,
  };

  const run = async () => {
    if (invalid) return; // field errors are already on screen; the api would reject the same input
    setStatus({ kind: "loading" });
    const body = { ...assumptions, n: N, seed: null };
    const here = async () => {
      const model = await loadStrategyModel();
      if (model) setStatus({ kind: "ready", result: localSimulation(model, track?.circuit_ref ?? null, body), local: true });
      return model !== null;
    };
    try {
      const { data, error, response } = await api.POST("/v1/strategy/simulate", { body });
      if (data) return setStatus({ kind: "ready", result: data, local: false });
      if (isOutage(response) && (await here())) return;
      if (response.status === 429) return setStatus({ kind: "error", message: "Too many simulations from you in the last minute. Wait a moment and try again." });
      const p = error as { code?: string; message?: string; detail?: unknown; strategy?: number } | undefined;
      if (p?.code && p.message) {
        return setStatus({ kind: "error", message: `${p.code}: ${p.message}`, ...(typeof p.strategy === "number" ? { strategy: p.strategy } : {}) });
      }
      setStatus({ kind: "error", message: typeof p?.detail === "string" ? p.detail : `The simulation failed (HTTP ${response.status}). Check the inputs and try again.` });
    } catch {
      if (await here()) return;
      setStatus({ kind: "error", message: "Couldn't reach the strategy service. Try again in a moment." });
    }
  };

  const serverError = (i: number): FieldError | undefined =>
    status.kind === "error" && status.strategy === i ? { code: "", message: status.message } : undefined;

  return (
    <div className="space-y-6">
      <div className={cn(panel, "grid gap-5 sm:grid-cols-2 lg:grid-cols-4")}>
        {races.length > 0 ? (
          <label className="space-y-1.5 sm:col-span-2">
            <span className={label}>Circuit</span>
            <select
              value={race ? race.round : ""}
              onChange={(e) => void pickRace(races.find((r) => r.round === Number(e.target.value)) ?? null)}
              className="min-h-11 w-full rounded-lg border border-carbon-700 bg-carbon-950 px-3 text-[17px] text-carbon-50 hover:border-carbon-500"
            >
              <option value="">Any circuit, average tyre wear</option>
              {races.map((r) => <option key={r.round} value={r.round}>{r.season} {r.name}</option>)}
            </select>
          </label>
        ) : null}
        <label className="space-y-1.5">
          <span className={label}>Race laps</span>
          <input
            type="number"
            min={20}
            max={80}
            value={Number.isNaN(totalLaps) ? "" : totalLaps}
            onChange={(e) => changeTotal(e.target.valueAsNumber)}
            className="condensed w-28 text-xl min-h-11 rounded-lg border border-carbon-700 bg-carbon-950 px-3 text-carbon-50 hover:border-carbon-500"
          />
        </label>
        <label className="space-y-1.5">
          <span className={label}>Pit loss: <span className="condensed text-lg font-bold text-carbon-50">{pitLoss} s</span></span>
          <input type="range" min={10} max={40} step={0.5} value={pitLoss} onChange={(e) => setPitLoss(e.target.valueAsNumber)} className={range} />
        </label>
        <label className="space-y-1.5">
          <span className={label}>Safety car chance: <span className="condensed text-lg font-bold text-carbon-50">{Math.round(safetyCar * 100)}%</span></span>
          <input type="range" min={0} max={1} step={0.05} value={safetyCar} onChange={(e) => setSafetyCar(e.target.valueAsNumber)} className={range} />
        </label>
        <label className="space-y-1.5">
          <span className={label}>Tyre wear: <span className="condensed text-lg font-bold text-carbon-50">{wear.toFixed(1)}×</span></span>
          <input type="range" min={0.5} max={2} step={0.1} value={wear} onChange={(e) => setWear(e.target.valueAsNumber)} className={range} />
        </label>
        <label className="space-y-1.5">
          <span className={label}>Fuel: <span className="condensed text-lg font-bold text-carbon-50">{fuel.toFixed(3)} s</span> per lap of fuel</span>
          <input type="range" min={0} max={0.1} step={0.005} value={fuel} onChange={(e) => setFuel(e.target.valueAsNumber)} className={range} />
        </label>
        <label className="flex min-h-11 cursor-pointer items-center gap-3 self-end text-[15px] text-carbon-200">
          <input type="checkbox" checked={wet} onChange={(e) => setWet(e.target.checked)} className="h-5 w-5 accent-brand" />
          Wet race
        </label>
        {track ? (
          <p className="text-[15px] text-carbon-200 sm:col-span-2 lg:col-span-4">
            {track.known
              ? `${track.race_name}: ${track.laps ? `${track.laps} laps, and ` : ""}tyre wear rated ${Math.round(track.deg_severity * 100)} out of 100. That rating is our own estimate, not a measurement.`
              : `${track.race_name}: we have no wear rating for this circuit, so average wear is used${track.laps ? "" : ". Set the race length yourself"}.`}{" "}
            {track.pit_loss
              ? `Pit loss starts at what a typical stop cost in the ${track.pit_loss.season} race here, measured from ${track.pit_loss.stops} stops: half of them cost between ${track.pit_loss.low_s.toFixed(1)} and ${track.pit_loss.high_s.toFixed(1)} s. `
              : "We couldn't measure pit loss here, so it stays where you set it. "}
            All of these are yours to change.
          </p>
        ) : null}
        {real.length > 0 ? (
          <label className="space-y-1.5 sm:col-span-2">
            <span className={label}>Add a strategy really used in this race</span>
            <select
              value="" disabled={strategies.length >= MAX_STRATEGIES}
              onChange={(e) => {
                const pick = real[Number(e.target.value)];
                if (!pick) return;
                // Recorded over the real distance: match it, then the other strategies stretch to fit.
                const laps = sum(pick.strategy.stints);
                setTotalLaps(laps);
                edit([...strategies.map((s) => fitTo(s, laps)), pick.strategy]);
              }}
              className="min-h-11 w-full rounded-lg border border-carbon-700 bg-carbon-950 px-3 text-[17px] text-carbon-50 hover:border-carbon-500 disabled:opacity-50"
            >
              <option value="">Choose a driver</option>
              {real.map((r, i) => <option key={r.driver} value={i}>{r.driver}: {r.strategy.stints.map((s) => `${s.compound.toLowerCase()} ${s.laps}`).join(", ")}</option>)}
            </select>
          </label>
        ) : null}
        {errors.form && <FieldMessage error={errors.form} />}
      </div>

      <ol className="space-y-4">
        {strategies.map((s, i) => (
          <li key={i}>
            <div className={cn(panel, "space-y-4")}>
              <div className="flex flex-wrap items-center gap-3">
                <span className="condensed text-[26px] font-bold leading-none">Strategy {i + 1}</span>
                <input
                  aria-label={`Strategy ${i + 1} name`}
                  value={s.name}
                  maxLength={40}
                  onChange={(e) => editOne(i, (x) => ({ ...x, name: e.target.value }))}
                  className="min-w-0 flex-1 min-h-11 rounded-lg border border-carbon-700 bg-carbon-950 px-3 text-carbon-50 hover:border-carbon-500"
                />
                <Button variant="ghost" size="sm" className="min-h-11 px-4 text-[15px] hover:bg-carbon-950" disabled={strategies.length <= 1} onClick={() => edit(strategies.filter((_, j) => j !== i))}>
                  Remove strategy
                </Button>
              </div>
              <StintBar label={`Strategy ${i + 1}`} stints={s.stints} onChange={(stints) => editOne(i, (x) => ({ ...x, stints }))} />
              <ul className="flex flex-wrap gap-3">
                {s.stints.map((stint, k) => (
                  <li key={k} className="flex items-center gap-3 rounded-lg bg-carbon-950 py-1 pl-3 pr-1">
                    <span className="text-sm text-carbon-200">
                      Stint {k + 1}, <span className="condensed text-base font-bold text-carbon-50">{stint.laps}</span> laps
                    </span>
                    <CompoundPicker
                      label={`Stint ${k + 1} compound`}
                      value={stint.compound}
                      onChange={(compound) => editOne(i, (x) => ({ ...x, stints: x.stints.map((y, j) => (j === k ? { ...y, compound } : y)) }))}
                    />
                    {s.stints.length > 1 && (
                      <button
                        type="button"
                        aria-label={`Remove stint ${k + 1}`}
                        className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-xl text-carbon-200 hover:bg-carbon-800 hover:text-carbon-50"
                        onClick={() => editOne(i, (x) => ({ ...x, stints: removeStint(x.stints, k) }))}
                      >
                        ×
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              <Button
                variant="secondary"
                size="sm"
                className={secondary}
                disabled={s.stints.length > MAX_STOPS || (s.stints.at(-1)?.laps ?? 0) < 2}
                onClick={() => editOne(i, (x) => ({ ...x, stints: addStint(x.stints) }))}
              >
                Add stint
              </Button>
              {(serverError(i) ?? errors.strategies[i]) && <FieldMessage error={(serverError(i) ?? errors.strategies[i])!} />}
            </div>
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" className={secondary} disabled={strategies.length >= MAX_STRATEGIES} onClick={() => edit([...strategies, anotherPlan(strategies.length + 1, totalLaps)])}>
          Add strategy
        </Button>
        <Button className="min-h-11 bg-brand px-5 text-[15px] font-bold" disabled={status.kind === "loading"} onClick={() => void run()}>
          Run simulation
        </Button>
      </div>

      <div aria-live="polite">
        {status.kind === "loading" && (
          <p role="status" className="text-carbon-200">
            Simulating…
          </p>
        )}
        {status.kind === "error" && status.strategy === undefined && <FieldMessage error={{ code: "", message: status.message }} />}
        {status.kind === "ready" && (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className={panel}>
              <ResultChart comparisons={status.result.comparisons} verdict={status.result.verdict} />
            </div>
            {"explanation" in status.result ? (
              <ExplanationCard explanation={status.result.explanation} source={status.result.explanation_source} />
            ) : (
              <p className={cn(panel, "self-start text-carbon-200")}>
                The strategy service can&apos;t be reached, so your browser ran the {N.toLocaleString("en")} races itself with the same model. The written explanation needs the service.
              </p>
            )}
          </div>
        )}
      </div>

      <RaceTimeline apiBaseUrl={apiBaseUrl} inputs={assumptions} circuitRef={track?.circuit_ref ?? null} />
    </div>
  );
}

function FieldMessage({ error }: { error: FieldError }) {
  return (
    <p role="alert" className="text-sm text-brand sm:col-span-2 lg:col-span-4">
      {error.message}
    </p>
  );
}

/** Splits the last stint in two on a different compound. */
function addStint(stints: StintValue[]): StintValue[] {
  const last = stints.at(-1);
  if (!last) return stints;
  const half = Math.floor(last.laps / 2);
  return [...stints.slice(0, -1), { ...last, laps: last.laps - half }, { compound: last.compound === "HARD" ? "MEDIUM" : "HARD", laps: half }];
}

/** Gives a removed stint's laps to its neighbour so the race stays covered. */
function removeStint(stints: StintValue[], k: number): StintValue[] {
  const into = k === 0 ? 1 : k - 1;
  const removed = stints[k]?.laps ?? 0;
  return stints.map((x, j) => (j === into ? { ...x, laps: x.laps + removed } : x)).filter((_, j) => j !== k);
}

/** One bar per strategy, split into stints; each pit stop is a slider (drag or arrow keys) between its neighbouring stints. */
function StintBar({ label, stints, onChange }: { label: string; stints: StintValue[]; onChange: (s: StintValue[]) => void }) {
  const total = sum(stints);
  const pct = (laps: number) => `${(laps / Math.max(total, 1)) * 100}%`;
  const starts = stints.map((_, k) => sum(stints.slice(0, k))); // laps completed before each stint
  const stops = stints.slice(0, -1).map((s, i) => {
    const lap = (starts[i] ?? 0) + s.laps;
    return { i, lap, min: lap - s.laps + 1, max: lap + (stints[i + 1]?.laps ?? 1) - 1 };
  });

  const onKey = (i: number) => (e: KeyboardEvent) => {
    const delta = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key];
    if (delta === undefined) return;
    e.preventDefault();
    onChange(moveBoundary(stints, i, delta));
  };
  const onDrag = (i: number, at: number) => (e: PointerEvent<HTMLDivElement>) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const bar = e.currentTarget.parentElement?.getBoundingClientRect();
    if (!bar || bar.width === 0) return;
    const target = Math.round(((e.clientX - bar.left) / bar.width) * total);
    if (target !== at) onChange(moveBoundary(stints, i, target - at));
  };

  return (
    <div className="relative h-10 touch-none select-none rounded-lg bg-carbon-950">
      {stints.map((s, k) => (
        <div
          key={k}
          aria-hidden
          className={cn("absolute inset-y-0 border-r-2 border-carbon-800 text-center text-xs font-bold leading-10 text-carbon-950", compoundClass[s.compound])}
          style={{ left: pct(starts[k] ?? 0), width: pct(s.laps) }}
        >
          {s.laps}
        </div>
      ))}
      {stops.map((p) => (
        <div
          key={p.i}
          role="slider"
          tabIndex={0}
          aria-label={`${label} pit stop ${p.i + 1}`}
          aria-valuemin={p.min}
          aria-valuemax={p.max}
          aria-valuenow={p.lap}
          aria-valuetext={`Pit stop at end of lap ${p.lap}`}
          onKeyDown={onKey(p.i)}
          onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
          onPointerMove={onDrag(p.i, p.lap)}
          className="absolute -inset-y-1 w-3 -translate-x-1/2 cursor-ew-resize rounded bg-white/90 outline-none ring-team focus-visible:ring-2"
          style={{ left: pct(p.lap) }}
        />
      ))}
    </div>
  );
}
