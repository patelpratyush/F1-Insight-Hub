"use client";

import type { components } from "@f1/contract";
import { cn, compoundClass } from "@f1/ui";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState, type PointerEvent } from "react";
import { browserApi } from "@/lib/browser-api";
import { isOutage } from "@/lib/saved-data";
import { loadStrategyModel, localTimeline } from "@/lib/strategy-model";
import { validateStrategyForm, type Compound, type StintValue } from "@/lib/strategy-form";
import { compoundAt, gapTo, nextStop, SERIES } from "@/lib/strategy-timeline";
import { liveryFor } from "@/three/car/livery";
import { STATIONARY_S } from "@/three/pit/pit-stop";
import { COMPOUNDS } from "@/three/types";
import { formatRaceTime } from "./result-chart";

const PitScene = dynamic(() => import("@/three/pit/pit-scene").then((m) => m.PitScene), { ssr: false });

export type TimelineIn = components["schemas"]["TimelineIn"];
type Timelines = components["schemas"]["TimelinesOut"];
interface Loaded {
  /** What the numbers belong to: the form may already have moved on. */
  inputs: TimelineIn;
  data: Timelines;
}

const panel = "rounded-[14px] bg-carbon-800 p-5 md:p-6";
const button = "min-h-11 rounded-lg bg-carbon-700 px-4 text-[15px] font-semibold hover:bg-carbon-500/40 disabled:opacity-50";

/** The expected race lap by lap, kept in step with the form. */
export function RaceTimeline({ apiBaseUrl, inputs, circuitRef = null }: { apiBaseUrl: string; inputs: Omit<TimelineIn, "safety_car_lap">; circuitRef?: string | null }) {
  const [safety, setSafety] = useState<number | null>(null);
  const body = JSON.stringify({ ...inputs, safety_car_lap: safety });
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const request = JSON.parse(body) as TimelineIn;
    const errors = validateStrategyForm({ strategies: request.strategies, n: 1 }, request.total_laps, request.wet);
    if (errors.form || Object.keys(errors.strategies).length > 0) return; // keep the last good picture while it's being edited
    let live = true;
    const load = async () => {
      const answer = await browserApi(apiBaseUrl).POST("/v1/strategy/timeline", { body: request }).catch(() => null);
      let data = answer?.data;
      if (!data && (!answer || isOutage(answer.response))) {
        const model = await loadStrategyModel(); // the same sums, done here
        if (model) data = localTimeline(model, circuitRef, request);
      }
      if (!live) return;
      const ok = Array.isArray(data?.strategies);
      setFailed(!ok);
      if (ok) setLoaded({ inputs: request, data: data! });
    };
    const wait = setTimeout(() => void load(), 250);
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [apiBaseUrl, body, circuitRef]);

  if (!loaded) return failed ? <p className={cn(panel, "text-carbon-200")}>The lap-by-lap view isn&apos;t available right now. The simulation above doesn&apos;t need it.</p> : null;
  return <Picture {...loaded} safety={safety} onSafety={setSafety} />;
}

function Picture({ inputs, data, safety, onSafety }: Loaded & { safety: number | null; onSafety: (lap: number | null) => void }) {
  const laps = inputs.total_laps;
  const [wanted, setLap] = useState(laps);
  const lap = Math.min(wanted, laps);
  const [playing, setPlaying] = useState(false);
  const [picked, setPicked] = useState(0);
  const chosen = Math.min(picked, data.strategies.length - 1);
  useEffect(() => {
    if (!playing) return;
    const t = setTimeout(() => (lap >= laps ? setPlaying(false) : setLap(lap + 1)), lap >= laps ? 0 : 140);
    return () => clearTimeout(t);
  }, [playing, lap, laps]);
  const names = data.strategies.map((s, i) => s.name || `Strategy ${i + 1}`);
  const gaps = useMemo(() => data.strategies.map((s) => gapTo(s, data.strategies[0]!)), [data]);
  const scrub = useCallback((n: number) => {
    setPlaying(false);
    setLap(n);
  }, []);

  return (
    <section aria-labelledby="timeline" className={cn(panel, "space-y-6")}>
      <div>
        <h2 id="timeline" className="condensed text-[26px] font-bold">The race lap by lap</h2>
        <p className="mt-1 max-w-3xl text-carbon-200">
          The lap times the simulation expects before luck is added. A model estimate from your assumptions, not data from a real race, and it ignores traffic, so it can&apos;t say where a car would run.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button" className="min-h-11 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950"
          onClick={() => {
            if (!playing && lap >= laps) setLap(1);
            setPlaying((p) => !p);
          }}
        >
          {playing ? "Pause" : "Play race"}
        </button>
        <input type="range" min={1} max={laps} value={lap} aria-label="Lap" aria-valuetext={`Lap ${lap} of ${laps}`} onChange={(e) => scrub(e.target.valueAsNumber)} className="h-11 min-w-40 flex-1 cursor-pointer accent-brand" />
        <output className="condensed min-w-24 text-right text-2xl font-bold tabular-nums">Lap {lap}/{laps}</output>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[620px] text-left tabular-nums">
          <caption className="sr-only">Every strategy at lap {lap}</caption>
          <thead className="text-sm text-carbon-500">
            <tr>{["Strategy", "Tyres", "Tyre life used", "Lap time", "Race time", `To ${names[0]}`].map((h, i) => <th key={h} scope="col" className={cn("pr-4 pb-1 font-normal", i > 2 && "text-right")}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {data.strategies.map((s, i) => {
              const compound = compoundAt(inputs.strategies[i]!.stints, lap);
              const age = (s.tyre_age[lap - 1] ?? 0) + 1;
              const cliff = data.tyres.find((t) => t.compound === compound)?.cliff_lap ?? null;
              const pit = s.stops.find((x) => x.lap === lap);
              return (
                <tr key={i} className="border-t border-carbon-950/60">
                  <th scope="row" className="py-2 pr-4 font-semibold">
                    <span aria-hidden className="mr-2 inline-block h-4 w-1.5 rounded-sm align-[-2px]" style={{ background: SERIES[i] }} />{names[i]}
                  </th>
                  <td className="pr-4"><span aria-hidden className={cn("mr-2 inline-block h-3 w-3 rounded-full", compoundClass[compound])} />{COMPOUNDS[compound].label}, {age} {age === 1 ? "lap" : "laps"}</td>
                  <td className="pr-4"><Life age={age} cliff={cliff} /></td>
                  <td className="condensed pr-4 text-right text-lg">{s.lap_time_s[lap - 1]?.toFixed(2)}{pit ? <span className="block text-xs text-carbon-200">pits, +{pit.loss_s.toFixed(1)}</span> : null}</td>
                  <td className="condensed pr-4 text-right text-lg">{formatRaceTime(s.cumulative_s[lap - 1] ?? 0)}</td>
                  <td className="condensed pr-4 text-right text-lg">{i === 0 ? "" : `${(gaps[i]![lap - 1] ?? 0) >= 0 ? "+" : "−"}${Math.abs(gaps[i]![lap - 1] ?? 0).toFixed(1)} s`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className={cn("grid gap-8", data.strategies.length > 1 ? "lg:grid-cols-2" : "max-w-3xl")}>
        {data.strategies.length > 1 ? (
          <LapChart title={`Gap to ${names[0]}`} note="Seconds. Higher is ahead." lines={gaps.map((g) => g.map((v) => -v))} names={names} lap={lap} onLap={scrub} format={(v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(v % 1 ? 1 : 0)}`} zero />
        ) : null}
        <LapChart title="Expected lap time" note="Seconds, without time lost in the pits. Lower is faster." lines={data.strategies.map((s) => s.lap_time_s)} names={names} lap={lap} onLap={scrub} format={(v) => v.toFixed(1)} />
      </div>

      <label className="flex flex-wrap items-center gap-3">
        <span className="text-carbon-200">Safety car on lap</span>
        <select className="min-h-11 rounded-lg bg-carbon-950 px-3 text-[17px]" value={safety ?? ""} onChange={(e) => onSafety(e.target.value ? Number(e.target.value) : null)}>
          <option value="">None</option>
          {Array.from({ length: laps }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
        </select>
        <span className="text-[15px] text-carbon-500">Stops in the four laps from then cost 40% less.</span>
      </label>

      <PitStops
        names={names} chosen={chosen} onChoose={setPicked} compound={compoundAt(inputs.strategies[chosen]!.stints, lap)}
        stints={inputs.strategies[chosen]!.stints} timeline={data.strategies[chosen]!} pitLoss={inputs.pit_loss_s} onLap={scrub} lap={lap}
      />
    </section>
  );
}

/** How much of the model's tyre life has gone. The model's idea of wear, not a measurement. */
function Life({ age, cliff }: { age: number; cliff: number | null }) {
  if (cliff === null) return <span className="text-carbon-500">No limit modelled</span>;
  const used = age / cliff;
  return (
    <span className="flex items-center gap-2" title={`Pace falls away after ${cliff} laps`}>
      <span aria-hidden className="h-2 w-24 rounded-full bg-carbon-950"><span className={cn("block h-2 rounded-full", used > 1 ? "bg-[#f08a4b]" : "bg-carbon-200")} style={{ width: `${Math.min(1, used) * 100}%` }} /></span>
      <span className="condensed">{Math.round(used * 100)}%{used > 1 ? " (worn out)" : ""}</span>
    </span>
  );
}

const W = 560;
const H = 230;
const P = { l: 46, r: 12, t: 12, b: 26 };

function LapChart({ title, note, lines, names, lap, onLap, format, zero = false }: {
  title: string; note: string; lines: number[][]; names: string[]; lap: number; onLap: (lap: number) => void; format: (v: number) => string; zero?: boolean;
}) {
  const laps = lines[0]?.length ?? 1;
  const all = lines.flat();
  const [rawLo, rawHi] = [Math.min(...all, ...(zero ? [0] : [])), Math.max(...all, ...(zero ? [0] : []))];
  const pad = Math.max(0.2, (rawHi - rawLo) * 0.08);
  const [lo, hi] = [rawLo - pad, rawHi + pad];
  const x = (n: number) => P.l + ((n - 1) / Math.max(1, laps - 1)) * (W - P.l - P.r);
  const y = (v: number) => P.t + ((hi - v) / (hi - lo)) * (H - P.t - P.b);
  const step = [0.5, 1, 2, 5, 10, 20, 50].find((s) => (hi - lo) / s <= 5) ?? 100;
  const ticks = Array.from({ length: Math.floor(hi / step) - Math.ceil(lo / step) + 1 }, (_, i) => (Math.ceil(lo / step) + i) * step);
  const at = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    onLap(Math.max(1, Math.min(laps, Math.round(1 + (((e.clientX - box.left) / box.width) * W - P.l) / ((W - P.l - P.r) / Math.max(1, laps - 1))))));
  };
  return (
    <figure>
      <figcaption><span className="condensed block text-xl font-bold">{title}</span><span className="text-[15px] text-carbon-200">{note}</span></figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title} by lap`} className="mt-2 w-full cursor-crosshair touch-pan-y"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          at(e);
        }}
        onPointerMove={(e) => e.buttons > 0 && at(e)}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke={zero && t === 0 ? "#a6abb6" : "#353943"} />
            <text x={P.l - 7} y={y(t) + 4} textAnchor="end" fontSize="12.5" fill="#a6abb6">{format(t)}</text>
          </g>
        ))}
        {[1, ...[10, 20, 30, 40, 50, 60, 70].filter((n) => n < laps - 3), laps].map((n) => <text key={n} x={x(n)} y={H - 6} textAnchor="middle" fontSize="12.5" fill="#a6abb6">{n}</text>)}
        <line x1={x(lap)} x2={x(lap)} y1={P.t} y2={H - P.b} stroke="#ffd60a" strokeWidth="1.5" />
        {lines.map((l, i) => <path key={i} d={l.map((v, n) => `${n ? "L" : "M"}${x(n + 1).toFixed(1)} ${y(v).toFixed(1)}`).join("")} fill="none" stroke={SERIES[i]} strokeWidth="2" strokeLinejoin="round" />)}
        {lines.map((l, i) => <circle key={i} cx={x(lap)} cy={y(l[lap - 1] ?? 0)} r="4.5" fill={SERIES[i]} stroke="#1a1c21" strokeWidth="2"><title>{`${names[i]}, lap ${lap}: ${format(+(l[lap - 1] ?? 0).toFixed(2))}`}</title></circle>)}
      </svg>
      {lines.length > 1 ? (
        <ul className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-[15px] text-carbon-200">
          {names.map((n, i) => <li key={i}><span aria-hidden className="mr-2 inline-block h-0.5 w-5 align-middle" style={{ background: SERIES[i] }} />{n}</li>)}
        </ul>
      ) : null}
    </figure>
  );
}

function PitStops({ names, chosen, onChoose, compound, stints, timeline, pitLoss, onLap, lap }: {
  names: string[]; chosen: number; onChoose: (i: number) => void; compound: Compound; stints: StintValue[]; timeline: Timelines["strategies"][number]; pitLoss: number; onLap: (lap: number) => void; lap: number;
}) {
  const [open, setOpen] = useState(false);
  const [slow, setSlow] = useState(false);
  const [play, setPlay] = useState<{ id: number; index: number; speed: number } | null>(null);
  const [phase, setPhase] = useState<string | null>(null);
  const livery = useMemo(() => liveryFor(null, SERIES[chosen]), [chosen]);
  const index = play && play.index < timeline.stops.length ? play.index : null;
  const stop = index === null ? (nextStop(timeline.stops, lap) ?? timeline.stops.at(-1) ?? null) : timeline.stops[index]!;
  const from = index === null ? compound : stints[index]!.compound;
  // Only new when a stop is started: the scene plays from the top each time it changes.
  const playing = useMemo(() => (play && index !== null ? { id: play.id, to: stints[index + 1]!.compound, speed: play.speed } : null), [play, index, stints]);
  const label = `${names[chosen]}'s car on ${COMPOUNDS[playing ? playing.to : compound].label.toLowerCase()} tyres in a pit box`;
  return (
    <div className="border-t border-carbon-950 pt-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="condensed text-xl font-bold">Pit stops</h3>
        {names.length > 1 ? (
          <select aria-label="Strategy shown" className="min-h-11 rounded-lg bg-carbon-950 px-3 text-[17px]" value={chosen} onChange={(e) => { setPlay(null); onChoose(Number(e.target.value)); }}>
            {names.map((n, i) => <option key={i} value={i}>{n}</option>)}
          </select>
        ) : null}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {timeline.stops.map((s, i) => (
          <button
            key={s.lap} type="button" aria-pressed={index === i} className={cn(button, index === i && "bg-carbon-50 text-carbon-950 hover:bg-white")}
            onClick={() => {
              setOpen(true);
              onLap(s.lap);
              setPlay((p) => ({ id: (p?.id ?? 0) + 1, index: i, speed: slow ? 0.25 : 1 }));
            }}
          >
            Lap {s.lap}: {COMPOUNDS[stints[i]!.compound].label.toLowerCase()} to {COMPOUNDS[stints[i + 1]!.compound].label.toLowerCase()}
          </button>
        ))}
        <label className="flex min-h-11 cursor-pointer items-center gap-2 px-2 text-carbon-200">
          <input type="checkbox" checked={slow} onChange={(e) => setSlow(e.target.checked)} className="h-5 w-5 accent-brand" />Slow motion
        </label>
        {!open ? <button type="button" className={button} onClick={() => setOpen(true)}>Show the car in 3D</button> : null}
      </div>
      {stop ? <Loss loss={stop.loss_s} full={pitLoss} safety={stop.under_safety_car} lap={stop.lap} /> : null}
      {open ? (
        <div className="relative mt-4 overflow-hidden rounded-[10px]">
          <PitScene className="aspect-[4/3] w-full sm:aspect-[2/1]" livery={livery} compound={from} stop={playing} onPhase={setPhase} label={label} />
          {phase ? <p aria-live="polite" className="condensed pointer-events-none absolute left-4 top-3 text-2xl font-bold">{phase}</p> : null}
          <p className="mt-2 text-[15px] text-carbon-500">Illustrative animation of a generic car. The people who do the work, about twenty of them, aren&apos;t shown.</p>
        </div>
      ) : null}
    </div>
  );
}

/** Splits the pit loss into standing still, which is short, and the slow pit lane, which isn't. */
function Loss({ loss, full, safety, lap }: { loss: number; full: number; safety: boolean; lap: number }) {
  const still = (STATIONARY_S / Math.max(loss, STATIONARY_S)) * 100;
  return (
    <div className="mt-4 max-w-2xl">
      <p className="text-carbon-200">
        The stop on lap {lap} costs {loss.toFixed(1)} s in all{safety ? ` instead of ${full.toFixed(1)} s, because the field is slow behind the safety car` : ""}.
      </p>
      <div aria-hidden className="mt-2 flex h-4 gap-[2px]" style={{ width: `${Math.min(100, (loss / full) * 100)}%` }}>
        <span className="rounded-l bg-carbon-50" style={{ width: `${still}%` }} />
        <span className="flex-1 rounded-r bg-carbon-500" />
      </div>
      <p className="mt-1.5 text-[15px] text-carbon-500">Standing still about {STATIONARY_S} s (a typical stop, not from your inputs), then {(loss - STATIONARY_S).toFixed(1)} s lost to the pit lane speed limit.</p>
    </div>
  );
}
