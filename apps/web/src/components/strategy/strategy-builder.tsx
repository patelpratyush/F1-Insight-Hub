"use client";

import { createApiClient, type components } from "@f1/contract";
import { Button, Card, cn, compoundClass } from "@f1/ui";
import { useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";
import { MAX_STOPS, MAX_STRATEGIES, moveBoundary, validateStrategyForm, type FieldError, type StintValue, type StrategyValue } from "@/lib/strategy-form";
import { CompoundPicker } from "./compound-picker";
import { ExplanationCard } from "./explanation-card";
import { ResultChart } from "./result-chart";

type Simulation = components["schemas"]["SimulationOut"];
type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ready"; result: Simulation }
  | { kind: "error"; message: string; strategy?: number };

const N = 5000;
const oneStop = (name: string, total: number): StrategyValue => {
  const first = Math.floor(total * 0.45);
  return { name, stints: [{ compound: "MEDIUM", laps: first }, { compound: "HARD", laps: total - first }] };
};
const sum = (stints: StintValue[]) => stints.reduce((t, x) => t + x.laps, 0);

/** Builds up to six strategies, validates them instantly, and runs the api's Monte Carlo comparison. */
export function StrategyBuilder({ apiBaseUrl }: { apiBaseUrl: string }) {
  const api = useMemo(() => createApiClient(apiBaseUrl), [apiBaseUrl]);
  const [totalLaps, setTotalLaps] = useState(57);
  const [pitLoss, setPitLoss] = useState(22);
  const [safetyCar, setSafetyCar] = useState(0.3);
  const [wet, setWet] = useState(false);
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
      edit(strategies.map((s) => ({ ...s, stints: s.stints.map((x, j) => (j === s.stints.length - 1 ? { ...x, laps: Math.max(1, x.laps + n - sum(s.stints)) } : x)) })));
    }
  };

  const run = async () => {
    if (invalid) return; // field errors are already on screen; the api would reject the same input
    setStatus({ kind: "loading" });
    try {
      const { data, error, response } = await api.POST("/v1/strategy/simulate", {
        body: { season: null, round: null, total_laps: totalLaps, pit_loss_s: pitLoss, safety_car_probability: safetyCar, wet, strategies, n: N, seed: null },
      });
      if (data) return setStatus({ kind: "ready", result: data });
      if (response.status === 429) return setStatus({ kind: "error", message: "Too many simulations from you in the last minute. Wait a moment and try again." });
      const p = error as { code?: string; message?: string; detail?: unknown; strategy?: number } | undefined;
      if (p?.code && p.message) {
        return setStatus({ kind: "error", message: `${p.code}: ${p.message}`, ...(typeof p.strategy === "number" ? { strategy: p.strategy } : {}) });
      }
      setStatus({ kind: "error", message: typeof p?.detail === "string" ? p.detail : `The simulation failed (HTTP ${response.status}). Check the inputs and try again.` });
    } catch {
      setStatus({ kind: "error", message: "Couldn't reach the strategy service. Try again in a moment." });
    }
  };

  const serverError = (i: number): FieldError | undefined =>
    status.kind === "error" && status.strategy === i ? { code: "", message: status.message } : undefined;

  return (
    <div className="space-y-6">
      <Card className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-sm">
          <span className="block text-carbon-500">Race laps</span>
          <input
            type="number"
            min={20}
            max={80}
            value={Number.isNaN(totalLaps) ? "" : totalLaps}
            onChange={(e) => changeTotal(e.target.valueAsNumber)}
            className="w-24 rounded border border-carbon-700 bg-carbon-800 px-2 py-1 tabular"
          />
        </label>
        <label className="space-y-1 text-sm">
          <span className="block text-carbon-500">Pit loss: {pitLoss} s</span>
          <input type="range" min={10} max={40} step={0.5} value={pitLoss} onChange={(e) => setPitLoss(e.target.valueAsNumber)} className="w-full" />
        </label>
        <label className="space-y-1 text-sm">
          <span className="block text-carbon-500">Safety car chance: {Math.round(safetyCar * 100)}%</span>
          <input type="range" min={0} max={1} step={0.05} value={safetyCar} onChange={(e) => setSafetyCar(e.target.valueAsNumber)} className="w-full" />
        </label>
        <label className="flex items-center gap-2 self-end text-sm">
          <input type="checkbox" checked={wet} onChange={(e) => setWet(e.target.checked)} />
          Wet race
        </label>
        {errors.form && <FieldMessage error={errors.form} />}
      </Card>

      <ol className="space-y-4">
        {strategies.map((s, i) => (
          <li key={i}>
            <Card className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <span className="rounded bg-carbon-800 px-2 py-0.5 text-xs font-bold uppercase tracking-widest text-carbon-200">Strategy {i + 1}</span>
                <input
                  aria-label={`Strategy ${i + 1} name`}
                  value={s.name}
                  maxLength={40}
                  onChange={(e) => editOne(i, (x) => ({ ...x, name: e.target.value }))}
                  className="flex-1 rounded border border-carbon-700 bg-carbon-800 px-2 py-1"
                />
                <Button variant="ghost" size="sm" disabled={strategies.length <= 1} onClick={() => edit(strategies.filter((_, j) => j !== i))}>
                  Remove strategy
                </Button>
              </div>
              <StintBar label={`Strategy ${i + 1}`} stints={s.stints} onChange={(stints) => editOne(i, (x) => ({ ...x, stints }))} />
              <ul className="flex flex-wrap gap-3">
                {s.stints.map((stint, k) => (
                  <li key={k} className="flex items-center gap-2 rounded border border-carbon-800 px-2 py-1">
                    <span className="text-xs text-carbon-500">
                      Stint {k + 1} · {stint.laps} laps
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
                        className="px-1 text-carbon-500 hover:text-white"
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
                disabled={s.stints.length > MAX_STOPS || (s.stints.at(-1)?.laps ?? 0) < 2}
                onClick={() => editOne(i, (x) => ({ ...x, stints: addStint(x.stints) }))}
              >
                Add stint
              </Button>
              {(serverError(i) ?? errors.strategies[i]) && <FieldMessage error={(serverError(i) ?? errors.strategies[i])!} />}
            </Card>
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" disabled={strategies.length >= MAX_STRATEGIES} onClick={() => edit([...strategies, oneStop(`Plan ${strategies.length + 1}`, totalLaps)])}>
          Add strategy
        </Button>
        <Button disabled={status.kind === "loading"} onClick={() => void run()}>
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
            <Card>
              <ResultChart comparisons={status.result.comparisons} />
            </Card>
            <ExplanationCard explanation={status.result.explanation} source={status.result.explanation_source} />
          </div>
        )}
      </div>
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
    <div className="relative h-8 touch-none select-none rounded bg-carbon-800">
      {stints.map((s, k) => (
        <div
          key={k}
          aria-hidden
          className={cn("absolute inset-y-0 border-r border-carbon-900 text-center text-xs font-bold leading-8 text-carbon-950", compoundClass[s.compound])}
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
