"use client";

import { browserApi } from "@/lib/browser-api";
import { isOutage } from "@/lib/saved-data";
import { cn } from "@f1/ui";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { teamStyle } from "@/components/team-theme";
import type { GridDriver } from "@/lib/grid";
import { samplingError, tally, type Simulation, type Tally } from "@/lib/prediction-order";
import { formatPct } from "./probability-bars";

const COUNTS = [100, 500, 1_000, 5_000, 10_000] as const;
const races = (n: number) => n.toLocaleString("en-GB");
const button = "min-h-11 rounded-lg bg-carbon-700 px-4 text-[15px] font-semibold hover:bg-carbon-500/40 disabled:opacity-50";
const field = "min-h-11 rounded-lg bg-carbon-950 px-3 text-[17px] tabular-nums";

/** Watches the simulation add up, and lets the reader run their own version of it. */
export function SimulationPanel({
  apiBaseUrl, published, cars, selected, onSelect, actual,
}: {
  apiBaseUrl: string; published: Simulation; cars: GridDriver[]; selected: string; onSelect: (ref: string) => void;
  /** Where the selected driver really finished; null when unknown or not classified. */
  actual: number | null;
}) {
  const [own, setOwn] = useState<Simulation | null>(null);
  const [showOwn, setShowOwn] = useState(false);
  const sim = showOwn && own ? own : published;
  const last = sim.checkpoints.length - 1;
  const [step, setStep] = useState(last);
  const [playing, setPlaying] = useState(false);
  const at = Math.min(step, last);
  useEffect(() => {
    if (!playing) return;
    if (at >= last) {
      const stop = setTimeout(() => setPlaying(false), 0);
      return () => clearTimeout(stop);
    }
    const t = setTimeout(() => setStep(at + 1), 550);
    return () => clearTimeout(t);
  }, [playing, at, last]);
  const show = (which: "published" | "own", of = own) => {
    setShowOwn(which === "own");
    setPlaying(false);
    setStep((which === "own" && of ? of : published).checkpoints.length - 1);
  };

  const now = tally(sim, selected, at);
  const end = tally(published, selected, published.checkpoints.length - 1);
  const car = cars.find((c) => c.ref === selected);
  if (!now || !end || !car) return null;
  return (
    <section aria-labelledby="simulation" className="rounded-[14px] bg-carbon-800 p-5 md:p-6" style={teamStyle(car.color)}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="simulation" className="condensed text-[26px] font-bold">Inside the simulation</h2>
          <p className="mt-1 max-w-2xl text-carbon-200">
            {sim.kind === "published"
              ? `The ${races(sim.n)} races behind this prediction, played again from the same starting number (seed ${sim.seed}).${sim.reproduced ? " They give exactly the published chances." : " They no longer give the published chances, so treat this view with caution."}`
              : `${races(sim.n)} new races with your assumptions (seed ${sim.seed}). This is a what-if, not the published prediction.`}
          </p>
        </div>
        <label className="space-y-1">
          <span className="block text-sm text-carbon-500">Driver</span>
          <select className={field} value={selected} onChange={(e) => onSelect(e.target.value)}>
            {cars.map((c) => <option key={c.ref} value={c.ref}>{c.name}</option>)}
          </select>
        </label>
      </div>

      {own ? (
        <div role="group" aria-label="Simulation shown" className="mt-4 flex flex-wrap gap-2">
          <button type="button" aria-pressed={!showOwn} className={cn(button, !showOwn && "bg-carbon-50 text-carbon-950 hover:bg-white")} onClick={() => show("published")}>Published</button>
          <button type="button" aria-pressed={showOwn} className={cn(button, showOwn && "bg-carbon-50 text-carbon-950 hover:bg-white")} onClick={() => show("own")}>Your what-if</button>
        </div>
      ) : null}

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button
          type="button" className="min-h-11 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950"
          onClick={() => {
            if (playing) return setPlaying(false);
            if (at >= last) setStep(0);
            setPlaying(true);
          }}
        >
          {playing ? "Pause" : "Watch it add up"}
        </button>
        <input
          type="range" min={0} max={last} value={at} aria-label="Races counted" aria-valuetext={`${races(now.n)} races`}
          onChange={(e) => {
            setPlaying(false);
            setStep(e.target.valueAsNumber);
          }}
          className="h-11 min-w-40 flex-1 cursor-pointer accent-brand"
        />
        <output className="condensed min-w-32 text-right text-2xl font-bold tabular-nums">{races(now.n)} races</output>
      </div>

      <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Histogram now={now} name={car.name} actual={sim.kind === "published" ? actual : null} />
        <Convergence sim={sim} selected={selected} at={at} name={car.name} />
      </div>
      {sim.kind === "scenario" ? (
        <p className="mt-4 border-l-2 border-timing-yellow pl-3 text-carbon-200">
          {car.name} wins {formatPct(tally(sim, selected, last)!.win)} of these races, against {formatPct(end.win)} in the published prediction.
        </p>
      ) : null}
      <WhatIf
        apiBaseUrl={apiBaseUrl} published={published}
        onResult={(result) => {
          setOwn(result);
          show("own", result);
        }}
      />
    </section>
  );
}

/** Where one driver finished, as a share of the races counted so far. */
function Histogram({ now, name, actual }: { now: Tally; name: string; actual: number | null }) {
  const bars = [...now.finishes.map((share, i) => ({ label: String(i + 1), share, title: `P${i + 1}` })), { label: "Out", share: now.retired, title: "Didn't finish" }];
  const top = Math.max(0.05, ...bars.map((b) => b.share));
  const best = now.finishes.indexOf(Math.max(...now.finishes));
  return (
    <figure className="min-w-0">
      <figcaption>
        <span className="condensed block text-xl font-bold">Where {name} finished</span>
        <span className="text-[15px] text-carbon-200">
          Most often P{best + 1} ({formatPct(now.finishes[best] ?? 0)} of races), out in {formatPct(now.retired)}.
          {actual !== null ? ` Really finished P${actual}, marked with an outline.` : ""}
        </span>
      </figcaption>
      <div aria-hidden className="mt-4 flex h-48 items-end gap-[2px]">
        {bars.map((b, i) => (
          <div key={b.label} title={`${b.title}: ${formatPct(b.share)}`} className={cn("group flex h-full min-w-0 flex-1 flex-col justify-end", i === bars.length - 1 && "ml-2 max-w-10 flex-[1.4]")}>
            <span className={cn("mb-1 text-center text-xs tabular-nums text-carbon-200", i === best || i === bars.length - 1 ? "" : "invisible group-hover:visible")}>{Math.round(b.share * 100)}%</span>
            <span
              className={cn("block rounded-t transition-[height] duration-300 motion-reduce:transition-none", i === bars.length - 1 ? "bg-carbon-500" : "bg-team", actual === i + 1 && i < bars.length - 1 && "outline-2 outline-offset-2 outline-carbon-50")}
              style={{ height: `${(b.share / top) * 82}%`, minHeight: b.share > 0 ? 2 : 0 }}
            />
          </div>
        ))}
      </div>
      <div aria-hidden className="flex gap-[2px] border-t border-carbon-500/50 pt-1 text-center text-xs text-carbon-500">
        {bars.map((b, i) => <span key={b.label} className={cn("min-w-0 flex-1", i === bars.length - 1 && "ml-2 max-w-10 flex-[1.4]", i < bars.length - 1 && i % 5 !== 4 && i !== 0 && "max-sm:invisible")}>{b.label}</span>)}
      </div>
      <Table caption={`Share of races ${name} finished in each position`} head={["Position", "Share of races"]} rows={bars.map((b) => [b.title, formatPct(b.share)])} />
    </figure>
  );
}

const W = 420;
const H = 210;
const PAD = { left: 44, right: 14, top: 12, bottom: 26 };

/** The win chance after more and more races, and how far luck alone could still move it. */
function Convergence({ sim, selected, at, name }: { sim: Simulation; selected: string; at: number; name: string }) {
  const points = useMemo(
    () => sim.checkpoints.map((_, i) => tally(sim, selected, i)!).map((t) => ({ n: t.n, p: t.win, e: samplingError(t.win, t.n) })),
    [sim, selected],
  );
  const shown = points.slice(0, at + 1);
  const lo = Math.log10(points[0]!.n);
  const hi = Math.log10(points.at(-1)!.n);
  const top = Math.max(0.04, ...points.map((p) => Math.min(1, p.p + Math.min(p.e, 0.12)))) * 1.08;
  const x = (n: number) => PAD.left + ((Math.log10(n) - lo) / Math.max(1e-9, hi - lo)) * (W - PAD.left - PAD.right);
  const y = (p: number) => H - PAD.bottom - (Math.min(top, Math.max(0, p)) / top) * (H - PAD.top - PAD.bottom);
  const line = shown.map((p, i) => `${i ? "L" : "M"}${x(p.n).toFixed(1)} ${y(p.p).toFixed(1)}`).join("");
  const band = [...shown.map((p) => `${x(p.n).toFixed(1)} ${y(p.p + p.e).toFixed(1)}`), ...[...shown].reverse().map((p) => `${x(p.n).toFixed(1)} ${y(p.p - p.e).toFixed(1)}`)].join("L");
  const end = shown.at(-1)!;
  const step = [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25].find((s) => top / s <= 4.5) ?? 0.25;
  const ticks = Array.from({ length: Math.floor(top / step) + 1 }, (_, i) => i * step);
  return (
    <figure className="min-w-0">
      <figcaption>
        <span className="condensed block text-xl font-bold">Win chance settling down</span>
        <span className="text-[15px] text-carbon-200">
          {formatPct(end.p)} after {races(end.n)} races, give or take {(end.e * 100).toFixed(1)} points from the number of races alone. The model can still be wrong by more.
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${name}'s win chance after each count of simulated races`} className="mt-3 w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke="#353943" />
            <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" fontSize="12" fill="#a6abb6">{+(t * 100).toFixed(1)}%</text>
          </g>
        ))}
        {[10, 100, 1_000, 10_000].filter((n) => n <= points.at(-1)!.n).map((n) => (
          <text key={n} x={x(n)} y={H - 7} textAnchor={n === 10 ? "start" : n === 10_000 ? "end" : "middle"} fontSize="12" fill="#a6abb6">{races(n)}</text>
        ))}
        <path d={`M${band}Z`} fill="var(--team)" opacity="0.28" />
        <path d={line} fill="none" stroke="#f4f5f7" strokeWidth="2" strokeLinejoin="round" />
        {shown.map((p) => (
          <circle key={p.n} cx={x(p.n)} cy={y(p.p)} r="4" fill="#f4f5f7" stroke="#1a1c21" strokeWidth="2">
            <title>{`${races(p.n)} races: ${formatPct(p.p)}`}</title>
          </circle>
        ))}
      </svg>
      <Table caption={`${name}'s win chance by number of races`} head={["Races", "Win chance", "Give or take"]} rows={points.map((p) => [races(p.n), formatPct(p.p), `${(p.e * 100).toFixed(1)} points`])} />
    </figure>
  );
}

function Table({ caption, head, rows }: { caption: string; head: string[]; rows: string[][] }) {
  return (
    <details className="mt-2 text-[15px] text-carbon-200">
      <summary className="flex min-h-11 cursor-pointer items-center">View as table</summary>
      <table className="tabular-nums">
        <caption className="sr-only">{caption}</caption>
        <thead><tr>{head.map((h) => <th key={h} scope="col" className="pr-8 text-left font-normal text-carbon-500">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c, i) => <td key={i} className="py-0.5 pr-8">{c}</td>)}</tr>)}</tbody>
      </table>
    </details>
  );
}

const NEEDS_SERVICE = "New simulations run on the live service, which can't be reached right now. The published one above still works.";

function WhatIf({ apiBaseUrl, published, onResult }: { apiBaseUrl: string; published: Simulation; onResult: (s: Simulation) => void }) {
  const [n, setN] = useState<number>(1_000);
  const [rain, setRain] = useState(Math.round(published.rain_probability * 100));
  const [safety, setSafety] = useState(Math.round(published.safety_car_rate * 100));
  const [seed, setSeed] = useState(1);
  const [state, setState] = useState<"idle" | "busy" | { error: string }>("idle");
  const run = async () => {
    setState("busy");
    try {
      const { data, response } = await browserApi(apiBaseUrl).GET("/v1/predictions/runs/{run_id}/scenario", {
        params: { path: { run_id: published.run_id }, query: { n, seed, rain: rain / 100, safety_car: safety / 100 } },
      });
      if (!data) return setState({ error: response.status === 429 ? "That's a lot of simulations in one minute. Wait a moment and try again." : isOutage(response) ? NEEDS_SERVICE : "The simulation failed. Try other values." });
      setState("idle");
      onResult(data);
    } catch {
      setState({ error: NEEDS_SERVICE });
    }
  };
  return (
    <details className="mt-6 border-t border-carbon-950 pt-3">
      <summary className="condensed flex min-h-11 cursor-pointer items-center text-xl font-bold">Try your own assumptions</summary>
      <form
        className="mt-2 grid gap-5 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <Field label="Races to simulate">
          <select className={cn(field, "w-full")} value={n} onChange={(e) => setN(Number(e.target.value))}>{COUNTS.map((c) => <option key={c} value={c}>{races(c)}</option>)}</select>
        </Field>
        <Field label={`Chance of rain: ${rain}%`}>
          <input type="range" min={0} max={100} step={5} value={rain} onChange={(e) => setRain(e.target.valueAsNumber)} className="h-11 w-full cursor-pointer accent-brand" />
        </Field>
        <Field label={`Chance of a safety car: ${safety}%`}>
          <input type="range" min={0} max={100} step={5} value={safety} onChange={(e) => setSafety(e.target.valueAsNumber)} className="h-11 w-full cursor-pointer accent-brand" />
        </Field>
        <Field label="Seed (same seed, same races)">
          <input type="number" min={0} max={2_147_483_647} value={seed} onChange={(e) => setSeed(Math.min(2_147_483_647, Math.max(0, Math.trunc(e.target.valueAsNumber || 0))))} className={cn(field, "w-full")} />
        </Field>
        <button type="submit" disabled={state === "busy"} className={cn(button, "sm:col-span-2 sm:justify-self-start")}>{state === "busy" ? "Simulating" : `Simulate ${races(n)} races`}</button>
        {typeof state === "object" ? <p role="alert" className="text-carbon-200 sm:col-span-2">{state.error}</p> : null}
      </form>
      <p className="mt-3 max-w-3xl text-[15px] text-carbon-200">
        Uses the published model, grid and ratings with your two chances. Rain adds randomness and retirements and a safety car closes gaps up; the model
        knows nothing about which drivers are good in the wet.
      </p>
    </details>
  );
}

const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="space-y-1.5">
    <span className="block text-[15px] text-carbon-200">{label}</span>
    {children}
  </label>
);
