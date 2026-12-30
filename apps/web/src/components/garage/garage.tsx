"use client";

import dynamic from "next/dynamic";
import { useMemo, useRef, useState } from "react";
import { cn } from "@f1/ui";
import { useFullscreen } from "@/hooks/use-fullscreen";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { byTeam, type GridDriver } from "@/lib/grid";
import { liveryFor } from "@/three/car/livery";
import type { PartLook } from "@/three/car/car-instance";
import type { View } from "@/three/car/car-viewer";
import { QualitySelect } from "@/three/scene/quality-select";
import { COMPOUNDS, type Compound } from "@/three/types";
import { PART_GUIDE } from "./parts-guide";

const CarViewer = dynamic(() => import("@/three/car/car-viewer").then((m) => m.CarViewer), { ssr: false });
const Airflow = dynamic(() => import("@/three/car/airflow").then((m) => m.Airflow), { ssr: false });

const VIEWS = {
  front: { name: "Front", camera: [8.2, 1.3, 0.01], target: [0, 0.5, 0] },
  quarter: { name: "Front corner", camera: [6.1, 1.9, 5.5], target: [-0.1, 0.45, 0] },
  side: { name: "Side", camera: [-0.15, 1.0, 9.6], target: [-0.15, 0.55, 0] },
  rear: { name: "Rear corner", camera: [-6.6, 2.0, 5.0], target: [-0.35, 0.45, 0] },
  top: { name: "Top", camera: [-0.15, 10.4, 0.6], target: [-0.15, 0.3, 0] },
  cockpit: { name: "Driver", camera: [-0.42, 1.02, 0], target: [2.2, 0.62, 0] },
} satisfies Record<string, View & { name: string }>;
type ViewId = keyof typeof VIEWS;

const MODES = {
  overview: { name: "Whole car", note: "Pick a part to see what it does. Drag to turn the car, scroll or pinch to zoom." },
  aero: { name: "Airflow", note: "Hand-drawn paths that show the idea: blue air passes over the car, amber air under it. This is an illustration, not a simulation or measured data." },
  tyres: { name: "Tyres", note: "Choose a compound to change the car's tyres." },
  suspension: { name: "Suspension", note: "Bodywork ghosted to show the wishbones, uprights and brake ducts." },
  power: { name: "Power unit", note: "Bodywork ghosted to show where the engine, turbo, motor generators, battery, fuel cell and gearbox sit. Shapes and positions are representative." },
  exploded: { name: "Exploded", note: "The car taken apart along its real joints." },
  wireframe: { name: "Wireframe", note: "The mesh the model is made of." },
} as const;
type Mode = keyof typeof MODES;

const COMPOUND_NOTES: Record<Compound, string> = {
  SOFT: "Most grip and quickest to warm up. It also wears fastest, so it suits qualifying and short stints.",
  MEDIUM: "The compromise: a little slower than the soft over one lap, and it lasts longer.",
  HARD: "Slowest to warm up and least grip, but it keeps its pace for the longest stints.",
  INTERMEDIATE: "Shallow grooves for a damp or drying track. It overheats quickly once the track is dry.",
  WET: "Deep grooves that clear standing water. Used when the track is too wet for the intermediate.",
};

const DEMO: GridDriver = { ref: "", code: "F1", name: "No driver", number: null, teamRef: "", teamName: "Plain livery", color: "#d7002a" };

const btn = (on: boolean) =>
  cn("min-h-11 rounded-lg px-3.5 text-[15px] font-semibold", on ? "bg-carbon-50 text-carbon-950" : "bg-carbon-700 text-carbon-50 hover:bg-carbon-500/40");

const partsOf = (id: string | null): string[] => PART_GUIDE.find((p) => p.id === id)?.parts ?? [];

function looksFor(mode: Mode, partId: string | null, isolated: boolean): ((part: string) => PartLook) | undefined {
  const only = partsOf(partId);
  if (isolated && only.length > 0) return (p) => (only.includes(p) ? "normal" : "hidden");
  if (mode === "suspension") return (p) => (/^(suspension|upright|wheel|rear_structure)/.test(p) ? "normal" : p.startsWith("pu_") ? "hidden" : "xray");
  if (mode === "power") return (p) => (/^(pu_|exhaust|floor)/.test(p) ? "normal" : "xray");
  return undefined;
}

export function Garage({ drivers, season, initial }: { drivers: GridDriver[]; season: number | null; initial: string | null }) {
  const teams = useMemo(() => byTeam(drivers), [drivers]);
  const [driverRef, setDriverRef] = useState(() => (drivers.find((d) => d.ref === initial) ?? drivers[0] ?? DEMO).ref);
  const driver = drivers.find((d) => d.ref === driverRef) ?? DEMO;
  const livery = useMemo(() => liveryFor(driver.teamRef, driver.color), [driver.teamRef, driver.color]);
  const [compound, setCompound] = useState<Compound>("SOFT");
  const [light, setLight] = useState(false);
  const [mode, setMode] = useState<Mode>("overview");
  const [partId, setPartId] = useState<string | null>(null);
  const [isolated, setIsolated] = useState(false);
  const [flapOpen, setFlapOpen] = useState(false);
  const [view, setView] = useState<{ id: ViewId | null; at: View }>({ id: "quarter", at: VIEWS.quarter });
  const reduced = useReducedMotion();
  const stage = useRef<HTMLDivElement>(null);
  const [full, toggleFull] = useFullscreen(stage);
  const part = PART_GUIDE.find((p) => p.id === partId) ?? null;

  const pickPart = (id: string) => {
    const next = PART_GUIDE.find((p) => p.id === id);
    if (!next) return;
    setPartId(id);
    if (id === "power-unit") setMode("power");
    else if (mode !== "overview" && mode !== "aero") setMode("overview");
    setView({ id: null, at: { camera: next.camera, target: next.target } });
  };
  const pickMode = (next: Mode) => {
    setMode(next);
    setPartId(null);
    setIsolated(false);
    const id: ViewId = next === "power" || next === "suspension" ? "rear" : next === "tyres" ? "side" : "quarter";
    setView({ id, at: next === "exploded" ? { camera: [7.4, 3.4, 7.2], target: [-0.1, 0.75, 0] } : VIEWS[id] });
  };

  const looks = useMemo(() => looksFor(mode, partId, isolated), [mode, partId, isolated]);
  const highlight = useMemo(() => {
    const p = isolated || mode === "power" ? undefined : PART_GUIDE.find((g) => g.id === partId);
    return p ? { parts: p.parts, at: p.at, radius: p.radius ?? 1.1 } : null;
  }, [mode, partId, isolated]);
  const dots = useMemo(() => (mode === "overview" || mode === "aero" ? PART_GUIDE.filter((p) => !isolated || p.id === partId) : []), [mode, isolated, partId]);

  return (
    <section className="flex flex-col gap-6 md:gap-8">
      <header>
        <h1 className="display text-5xl md:text-7xl">Garage</h1>
        <p className="mt-2 max-w-2xl text-lg text-carbon-200">Walk round the car, see what each part does and take it apart.</p>
      </header>

      <div ref={stage} className="overflow-hidden rounded-[14px] bg-carbon-800 lg:grid lg:grid-cols-[minmax(0,1fr)_340px] [&:fullscreen]:rounded-none">
        <div className="relative">
          <div className={cn("aspect-[4/3] w-full sm:aspect-[16/10]", full ? "lg:h-dvh" : "lg:aspect-auto lg:h-[620px]")}>
            <CarViewer
              label={`${driver.teamName} coloured Formula 1 car in a studio${part ? `, showing the ${part.name.toLowerCase()}` : ""}`}
              className="h-full w-full"
              livery={livery} number={driver.number} code={driver.code} compound={compound} tone={light ? "light" : "dark"} view={view.at}
              looks={looks} wireframe={mode === "wireframe"} exploded={mode === "exploded"} flapOpen={flapOpen} detail={mode === "power" || mode === "exploded" ? "high" : undefined} highlight={highlight}
              dots={dots} activeDot={partId} onDot={pickPart} animate={mode === "aero" && !reduced}
              fallback={<p className="text-carbon-200">The part descriptions beside this panel don&apos;t need it.</p>}
            >
              {mode === "aero" ? <Airflow moving={!reduced} /> : null}
            </CarViewer>
          </div>
          <div role="group" aria-label="Camera" className="flex gap-1.5 overflow-x-auto p-3 lg:absolute lg:inset-x-0 lg:bottom-0 lg:flex-wrap">
            {(Object.keys(VIEWS) as ViewId[]).map((id) => (
              <button key={id} type="button" aria-pressed={view.id === id} onClick={() => setView({ id, at: { ...VIEWS[id] } })} className={cn(btn(view.id === id), "shrink-0")}>
                {VIEWS[id].name}
              </button>
            ))}
            <span className="hidden flex-1 lg:block" />
            <button type="button" onClick={() => { setPartId(null); setIsolated(false); setMode("overview"); setFlapOpen(false); setView({ id: "quarter", at: { ...VIEWS.quarter } }); }} className={cn(btn(false), "shrink-0")}>Reset</button>
            <button type="button" aria-pressed={light} onClick={() => setLight((v) => !v)} className={cn(btn(light), "shrink-0")}>Light studio</button>
            {toggleFull ? <button type="button" onClick={toggleFull} className={cn(btn(false), "shrink-0")}>{full ? "Exit full screen" : "Full screen"}</button> : null}
          </div>
        </div>

        <div className={cn("flex flex-col gap-5 overflow-y-auto p-5", full ? "lg:h-dvh" : "lg:h-[620px]")}>
          <div aria-live="polite">
            {part ? (
              <article>
                <h2 className="condensed text-[26px] font-bold">{part.name}</h2>
                <p className="mt-2 text-[17px] leading-relaxed">{part.what}</p>
                <p className="mt-3 leading-relaxed text-carbon-200">{part.how}</p>
                <p className="mt-3 border-l-2 border-timing-yellow pl-3 text-[15px] leading-relaxed text-carbon-200">{part.season}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button type="button" aria-pressed={isolated} onClick={() => setIsolated((v) => !v)} className={btn(isolated)}>Show only this part</button>
                  {part.id === "rear-wing" ? (
                    <button type="button" aria-pressed={flapOpen} onClick={() => setFlapOpen((v) => !v)} className={btn(flapOpen)}>{flapOpen ? "Close flap" : "Open flap"}</button>
                  ) : null}
                </div>
              </article>
            ) : mode === "tyres" ? (
              <article>
                <h2 className="condensed text-[26px] font-bold">{COMPOUNDS[compound].label}</h2>
                <p className="mt-2 text-[17px] leading-relaxed">{COMPOUND_NOTES[compound]}</p>
              </article>
            ) : (
              <article>
                <h2 className="condensed text-[26px] font-bold">{MODES[mode].name}</h2>
                <p className="mt-2 leading-relaxed text-carbon-200">{MODES[mode].note}</p>
              </article>
            )}
          </div>
          <div>
            <h3 className="mb-2 text-sm text-carbon-500">Parts</h3>
            <ul className="flex flex-wrap gap-1.5">
              {PART_GUIDE.map((p) => (
                <li key={p.id}>
                  <button type="button" aria-pressed={p.id === partId} onClick={() => pickPart(p.id)} className={btn(p.id === partId)}>{p.name}</button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="grid gap-6 rounded-[14px] bg-carbon-800 p-5 md:grid-cols-2 md:p-6">
        <div className="space-y-5">
          <div role="group" aria-labelledby="garage-view">
            <h2 id="garage-view" className="condensed mb-2 text-xl font-bold">View</h2>
            <div className="flex flex-wrap gap-1.5">
              {(Object.keys(MODES) as Mode[]).map((m) => (
                <button key={m} type="button" aria-pressed={mode === m} onClick={() => pickMode(m)} className={btn(mode === m)}>{MODES[m].name}</button>
              ))}
            </div>
          </div>
          <div role="group" aria-labelledby="garage-tyres">
            <h2 id="garage-tyres" className="condensed mb-2 text-xl font-bold">Tyre compound</h2>
            <div className="flex flex-wrap gap-1.5">
              {(Object.keys(COMPOUNDS) as Compound[]).map((c) => (
                <button key={c} type="button" aria-pressed={compound === c} onClick={() => setCompound(c)} className={cn(btn(compound === c), "inline-flex items-center gap-2")}>
                  <span aria-hidden="true" className="size-3.5 rounded-full border-[3px]" style={{ borderColor: COMPOUNDS[c].color }} />
                  {COMPOUNDS[c].label}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="space-y-5">
          <div>
            <h2 className="condensed mb-2 text-xl font-bold">Driver{season ? `, ${season}` : ""}</h2>
            {teams.length > 0 ? (
              <label className="block">
                <span className="sr-only">Driver</span>
                <select value={driverRef} onChange={(e) => setDriverRef(e.target.value)} className="min-h-11 w-full rounded-lg bg-carbon-700 px-3 text-[17px]">
                  {teams.map((t) => (
                    <optgroup key={t.ref} label={t.name}>
                      {t.drivers.map((d) => (
                        <option key={d.ref} value={d.ref}>{d.number !== null ? `${d.number}  ` : ""}{d.name}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
            ) : (
              <p className="text-carbon-200">The team list can&apos;t be loaded right now, so the car wears a plain livery.</p>
            )}
          </div>
          <QualitySelect />
          <p className="text-[15px] leading-relaxed text-carbon-500">
            Every team shares one representative 2022-style car. The liveries are original designs in each team&apos;s colours, not copies of the real cars. Model adapted from{" "}
            <a className="underline" href="https://sketchfab.com/3d-models/f1-2022-concept-car-47bd9f66d55141958e09b7c75edfdab4">F1 2022 concept car</a> by The_3D_Dude,{" "}
            <a className="underline" href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
          </p>
        </div>
      </div>
    </section>
  );
}
