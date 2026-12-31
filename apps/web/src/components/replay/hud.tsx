"use client";

import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { cn } from "@f1/ui";
import type { ReplayClock } from "@/lib/replay-clock";
import { normalizeTrack } from "@/lib/track-geometry";
import type { CircuitLine } from "@/three/circuit/circuit-line";
import { partnerTime, type GapAt, type ReplayLap, type SyncMode } from "@/three/replay/lap-data";
import { COMPOUNDS } from "@/three/types";
import { clockText, type Entry } from "./model";

export const HUD_PARTS = {
  time: "Lap time and sector",
  gap: "Gap",
  car: "Speed, gear and pedals",
  rpm: "Engine speed",
  other: "Second car",
  place: "Distance round the lap",
  map: "Mini map",
} as const;
export type HudPart = keyof typeof HUD_PARTS;
export const HUD_PRESETS: Record<"minimal" | "standard" | "full" | "hidden", readonly HudPart[]> = {
  hidden: [],
  minimal: ["time", "gap"],
  standard: ["time", "gap", "car", "rpm", "map"],
  full: ["time", "gap", "car", "rpm", "other", "place", "map"],
};

// Where the shift lights start and finish. Our choice, not the car's: the feed has engine speed only.
const RPM_FROM = 9000;
const RPM_TO = 12000;
const LIGHTS = 12;
const MAP = 100;

interface HudProps {
  clock: ReplayClock;
  gapAt: GapAt;
  line: CircuitLine;
  laps: [ReplayLap, ReplayLap | null];
  names: [Entry, Entry | null];
  /** Which car the main readout follows. */
  focus: 0 | 1;
  sync: SyncMode;
  parts: ReadonlySet<HudPart>;
  /** Both cars get a full readout, one for each picture. */
  split: boolean;
}

/** Live readouts over the picture. Written straight to the page on each frame, so React has nothing to re-render. */
export function Hud({ clock, gapAt, line, laps, names, focus, sync, parts, split }: HudProps) {
  const root = useRef<HTMLDivElement>(null);
  const map = useMemo(() => normalizeTrack(line.source.x, line.source.y, MAP, 8), [line]);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const slots = new Map<string, HTMLElement | SVGElement>();
    el.querySelectorAll<HTMLElement | SVGElement>("[data-h]").forEach((n) => slots.set(n.dataset.h!, n));
    const text = (key: string, value: string) => {
      const n = slots.get(key);
      if (n && n.textContent !== value) n.textContent = value;
    };
    const style = (key: string, name: string, value: string) => slots.get(key)?.style.setProperty(name, value);

    const draw = (ms: number) => {
      const t = ms / 1000;
      const [a, b] = laps;
      const times = [t, b ? partnerTime(sync, a, b, t) : t] as const;
      const read = [a.read(times[0]), b ? b.read(times[1]) : null] as const;
      read.forEach((r, i) => {
        if (!r) return;
        text(`${i}.speed`, String(Math.round(r.speed_kph)));
        text(`${i}.gear`, r.gear === 0 ? "N" : String(r.gear));
        text(`${i}.rpm`, (Math.round(r.rpm / 10) * 10).toLocaleString("en-GB"));
        style(`${i}.throttle`, "transform", `scaleX(${Math.max(0, Math.min(1, r.throttle_pct / 100))})`);
        style(`${i}.brake`, "opacity", r.brake ? "1" : "0.16");
        const lit = Math.round(((r.rpm - RPM_FROM) / (RPM_TO - RPM_FROM)) * LIGHTS);
        slots.get(`${i}.lights`)?.setAttribute("data-lit", String(Math.max(0, Math.min(LIGHTS, lit))));
        slots.get(`${i}.lights`)?.childNodes.forEach((n, k) => {
          (n as HTMLElement).style.opacity = k < lit ? "1" : "0.18";
        });
        const f = r.progress_m / line.step;
        const p = map.points[Math.floor(f) % map.points.length];
        if (p) slots.get(`${i}.dot`)?.setAttribute("transform", `translate(${p[0]} ${p[1]})`);
      });
      const main = read[focus] ?? read[0];
      text("time", clockText(times[focus] * 1000));
      const s = line.source.sectors_m;
      text("sector", s.length === 2 ? `Sector ${main.progress_m < s[0]! ? 1 : main.progress_m < s[1]! ? 2 : 3}` : "");
      text("distance", `${Math.round(main.progress_m).toLocaleString("en-GB")} m`);
      text("percent", `${Math.min(100, (main.progress_m / line.length) * 100).toFixed(0)}% of the lap`);
      const second = read[1];
      if (second) {
        const name = (i: 0 | 1) => names[i]?.label ?? "";
        if (sync === "time") {
          const gap = gapAt(t);
          const metres = Math.abs(read[0].progress_m - second.progress_m);
          text("gap", Math.abs(gap) < 0.0005 ? "Level" : `${name(gap > 0 ? 0 : 1)} +${Math.abs(gap).toFixed(3)}`);
          text("gap2", `about ${metres < 10 ? metres.toFixed(1) : Math.round(metres)} m apart`);
        } else {
          const gap = times[1] - times[0];
          const faster = read[0].speed_kph - second.speed_kph;
          text("gap", Math.abs(gap) < 0.0005 ? "Level" : `${name(gap > 0 ? 0 : 1)} +${Math.abs(gap).toFixed(3)}`);
          text("gap2", Math.abs(faster) < 1 ? "same speed here" : `${name(faster > 0 ? 0 : 1)} ${Math.abs(Math.round(faster))} km/h faster here`);
        }
      }
    };
    draw(clock.t);
    return clock.subscribeFrame(draw);
  }, [clock, gapAt, laps, names, focus, sync, parts, split, line, map]);

  const has = (p: HudPart) => parts.has(p);
  if (parts.size === 0) return null;
  const main = split ? 0 : focus;
  const other = split ? 1 : ((1 - focus) as 0 | 1);
  return (
    <div ref={root} aria-hidden="true" className="tabular-nums pointer-events-none absolute inset-0 select-none text-carbon-50 [text-shadow:0_1px_3px_rgb(0_0_0/0.75)]">
      <div className="absolute inset-x-0 top-0 h-28 bg-gradient-to-b from-carbon-950/70 to-transparent" />
      <div className="absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-carbon-950/80 to-transparent" />
      {split ? <div className="absolute bg-carbon-950 portrait:inset-x-0 portrait:top-1/2 portrait:h-0.5 landscape:inset-y-0 landscape:left-1/2 landscape:w-0.5" /> : null}
      {has("time") ? (
        <div className="absolute left-3 top-2.5 md:left-5 md:top-4">
          <p data-h="time" className="condensed text-3xl font-bold leading-none md:text-5xl" />
          <p className="mt-1 text-xs font-semibold text-carbon-200 md:text-sm">
            <span data-h="sector" /> · Lap {names[focus]?.ref.lap ?? names[0].ref.lap}
          </p>
        </div>
      ) : null}
      {has("gap") && laps[1] ? (
        <div className={cn("absolute top-2.5 text-right md:top-4", has("map") ? "right-[104px] md:right-[172px]" : "right-3 md:right-5")}>
          <p data-h="gap" className="condensed text-xl font-bold leading-none md:text-3xl" />
          <p data-h="gap2" className="mt-1 text-xs text-carbon-200 md:text-sm" />
        </div>
      ) : null}
      {has("map") ? (
        <svg viewBox={`0 0 ${MAP} ${MAP}`} className="absolute right-2 top-2 h-[88px] w-[88px] drop-shadow-[0_1px_2px_rgb(0_0_0/0.8)] md:right-4 md:top-3 md:h-36 md:w-36">
          <path d={`${map.path}Z`} fill="none" stroke="#0b0b0d" strokeOpacity={0.55} strokeWidth={5} strokeLinejoin="round" />
          <path d={`${map.path}Z`} fill="none" stroke="#f5f5f7" strokeWidth={2} strokeLinejoin="round" />
          {names.map((n, i) => (n && laps[i] ? <circle key={i} data-h={`${i}.dot`} r={4} fill={n.color} stroke="#0b0b0d" strokeWidth={1.4} /> : null)).reverse()}
        </svg>
      ) : null}
      <div className="absolute inset-x-3 bottom-3 flex items-end justify-between gap-3 md:inset-x-5 md:bottom-5">
        {has("car") || has("rpm") ? <CarReadout i={main} entry={names[main] ?? names[0]} lap={laps[main] ?? laps[0]} has={has} /> : <span />}
        {has("place") ? (
          <p className="hidden pb-1 text-center text-sm lg:block">
            <span data-h="distance" className="condensed block text-2xl font-bold leading-none" />
            <span data-h="percent" className="text-carbon-200" />
          </p>
        ) : null}
        {(has("other") || split) && laps[1] && names[1] && (has("car") || has("rpm")) ? (
          <CarReadout i={other} entry={names[other] ?? names[1]} lap={laps[other] ?? laps[1]} has={has} right />
        ) : null}
      </div>
    </div>
  );
}

function CarReadout({ i, entry, lap, has, right = false }: { i: 0 | 1; entry: Entry; lap: ReplayLap; has: (p: HudPart) => boolean; right?: boolean }) {
  const tyre = lap.compound ? COMPOUNDS[lap.compound] : null;
  return (
    <div className="w-[min(46%,9.5rem)] md:w-64">
      <p className="mb-1 flex items-center gap-2 text-sm font-semibold md:text-base">
        <span className="h-4 w-1 rounded-sm" style={{ background: entry.color }} />
        {entry.label}
        {entry.number !== null ? <span className="text-carbon-200">{entry.number}</span> : null}
        {tyre ? <Dot color={tyre.color}>{tyre.short}</Dot> : null}
      </p>
      {has("rpm") ? (
        <div data-h={`${i}.lights`} className="mb-1.5 flex gap-[3px]">
          {Array.from({ length: LIGHTS }, (_, k) => (
            <span key={k} className="h-1.5 flex-1 rounded-[1px] md:h-2" style={{ background: k < 4 ? "#00d26a" : k < 8 ? "#ff2a3c" : "#9a7bff" }} />
          ))}
        </div>
      ) : null}
      {has("car") ? (
        <>
          <div className="flex items-end gap-3 md:gap-4">
            <p className="condensed leading-none">
              <span data-h={`${i}.speed`} className="inline-block min-w-[3ch] text-4xl font-bold md:text-6xl" />
              <span className="ml-1 text-xs text-carbon-200 md:text-sm">km/h</span>
            </p>
            <p className="condensed leading-none">
              <span data-h={`${i}.gear`} className="text-3xl font-bold md:text-5xl" />
              <span className="ml-1 hidden text-sm text-carbon-200 md:inline">gear</span>
            </p>
          </div>
          <div className="mt-2 grid grid-cols-[1fr_auto] items-center gap-2 text-[11px] font-semibold md:text-xs">
            <span className="relative h-3 overflow-hidden rounded-[2px] bg-carbon-50/20">
              <span data-h={`${i}.throttle`} className="absolute inset-0 origin-left bg-timing-green" />
            </span>
            <span data-h={`${i}.brake`} className="rounded-[2px] bg-brand px-1.5 leading-4 [text-shadow:none]">BRAKE</span>
          </div>
          {has("rpm") && !right ? (
            <p className="mt-1 hidden text-xs text-carbon-200 md:block"><span data-h={`${i}.rpm`} /> rpm</p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

function Dot({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span className="inline-grid h-5 w-5 place-items-center rounded-full border-2 bg-carbon-950 text-[10px] font-bold leading-none [text-shadow:none]" style={{ borderColor: color }}>
      {children}
    </span>
  );
}
