"use client";

import dynamic from "next/dynamic";
import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@f1/ui";
import { DeltaChart } from "@/components/telemetry/delta-chart";
import { SectorBars } from "@/components/telemetry/sector-bars";
import { TraceChart, type Playhead } from "@/components/telemetry/trace-chart";
import { TrackMap } from "@/components/telemetry/track-map";
import { useFullscreen } from "@/hooks/use-fullscreen";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { useClock, useClockStatus, useClockTime } from "@/hooks/use-replay-clock";
import type { ReplayClock } from "@/lib/replay-clock";
import { indexAtValue, resample, valueAt } from "@/lib/track-geometry";
import { CAMERA_MODES, CAMERAS, type CameraMode } from "@/three/cameras/modes";
import { CircuitLine } from "@/three/circuit/circuit-line";
import { ReplayEngine, type CarId, type Spacing } from "@/three/replay/engine";
import { gapSeconds, positionGap, ReplayLap, type GapAt, type SyncMode } from "@/three/replay/lap-data";
import { stripPaint, type PaintMode } from "@/three/replay/paint";
import type { Visibility } from "@/three/replay/replay-scene";
import { QualitySelect } from "@/three/scene/quality-select";
import { useQualityState } from "@/three/scene/use-quality";
import { parseCompound } from "@/three/types";
import { CornerPanel } from "./corner-panel";
import { Hud, HUD_PARTS, HUD_PRESETS, type HudPart } from "./hud";
import { circuitKind, cornerName, type Entry } from "./model";
import { Choice, Transport, type Segment } from "./transport";
import type { ReplayLoad } from "./use-replay-data";

const ReplayScene = dynamic(() => import("@/three/replay/replay-scene").then((m) => m.ReplayScene), { ssr: false });

const VIEWS = { scene: "3D view", map: "2D map", charts: "Comparison" } as const;
type View = keyof typeof VIEWS;
const CHANNELS = ["speed_kph", "throttle_pct", "brake", "gear", "rpm"] as const;
type Preset = keyof typeof HUD_PRESETS;

const chip = (on: boolean) =>
  cn("min-h-11 rounded-lg px-3.5 text-[15px] font-semibold", on ? "bg-carbon-50 text-carbon-950" : "bg-carbon-700 text-carbon-50 hover:bg-carbon-500/40");

export function ReplayStudio({ data, names }: { data: Extract<ReplayLoad, { kind: "ready" }>; names: [Entry, Entry | null] }) {
  const { compare, track, place } = data;
  const reduced = useReducedMotion();
  const [first, second] = names;
  const durationMs = Math.round(Math.max(compare.a.time_s.at(-1) ?? 0, second ? (compare.b.time_s.at(-1) ?? 0) : 0) * 1000);
  const clock = useClock({ durationMs, startPaused: reduced });
  const { playing } = useClockStatus(clock);
  const quality = useQualityState();

  const [compoundA, compoundB] = [parseCompound(first.lap?.compound), parseCompound(second?.lap?.compound)];
  const model = useMemo(() => {
    if (!place || typeof place === "string") return null;
    const line = new CircuitLine(place.circuit);
    const a = new ReplayLap(compare.a, place.a, compoundA);
    const b = place.b ? new ReplayLap(compare.b, place.b, compoundB) : null;
    return { line, engine: new ReplayEngine(line, a, b), laps: [a, b] as [ReplayLap, ReplayLap | null] };
  }, [place, compare, compoundA, compoundB]);

  // One gap for the whole page. Positions when we have them, distance driven when we don't.
  const gapAt = useMemo((): GapAt => (model?.laps[1] ? positionGap(model.laps[0], model.laps[1]) : (t) => gapSeconds(compare, t)), [model, compare]);

  const no3d = typeof place === "string" ? place : quality.supported === false ? "This browser can't draw 3D graphics." : null;
  const [picked, setView] = useState<View | null>(null);
  const view: View = picked === "scene" && no3d ? "map" : (picked ?? (no3d ? "map" : "scene"));

  const [camera, setCamera] = useState<CameraMode>("chase");
  const [resetKey, setResetKey] = useState(0);
  const [focus, setFocus] = useState<CarId>("a");
  const [split, setSplit] = useState(false);
  const [sync, setSync] = useState<SyncMode>("time");
  const [spacing, setSpacing] = useState<Spacing>("apart");
  const [show, setShow] = useState<Record<CarId, Visibility>>({ a: "solid", b: "solid" });
  const [paintMode, setPaintMode] = useState<PaintMode>("off");
  const [hud, setHud] = useState<ReadonlySet<HudPart>>(() => new Set(HUD_PRESETS.standard));
  const [corner, setCorner] = useState<number | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [full, toggleFull] = useFullscreen(stage);
  const preset = (Object.keys(HUD_PRESETS) as Preset[]).find((p) => HUD_PRESETS[p].length === hud.size && HUD_PRESETS[p].every((x) => hud.has(x)));

  const corners = useMemo(() => (place && typeof place !== "string" ? place.corners : []), [place]);
  const segments = useMemo((): Segment[] => {
    const list: Segment[] = [{ id: "lap", label: "Whole lap", start: 0, end: durationMs }];
    if (!model) return list;
    const at = (s: number) => model.laps[0].timeAtProgress(s) * 1000;
    const { sectors_m, corners: found, turns } = model.line.source;
    const official = turns.length > 0;
    const lapEnd = model.laps[0].seconds * 1000;
    if (sectors_m.length === 2) {
      const cuts = [0, at(sectors_m[0]!), at(sectors_m[1]!), lapEnd];
      for (let i = 0; i < 3; i++) list.push({ id: `sector${i + 1}`, label: `Sector ${i + 1}`, start: cuts[i]!, end: cuts[i + 1]! });
    }
    const zones = corners.length > 0
      ? corners.map((c) => ({ label: cornerName(c, official), from: c.start_m, to: c.end_m }))
      : found.map((c) => ({ label: cornerName({ numbers: [c.number], turns: c.turns }, official), from: Math.max(0, c.start_m - 80), to: Math.min(model.line.length, c.end_m + 60) }));
    zones.forEach((z, i) => {
      const [start, end] = [at(z.from), at(z.to)];
      if (end > start) list.push({ id: `corner${i}`, label: z.label, start, end });
    });
    return list;
  }, [model, corners, durationMs]);

  const paint = useMemo(() => (model && paintMode !== "off" ? stripPaint(paintMode, model.laps, [first.color, second?.color ?? first.color]) : undefined), [model, paintMode, first.color, second?.color]);
  const looks = useMemo(() => ({
    a: { livery: first.livery, number: first.number, code: first.code },
    b: second ? { livery: second.livery, number: second.number, code: second.code } : null,
  }), [first, second]);

  const watchCorner = (i: number) => {
    const segment = segments.find((s) => s.id === `corner${i}`);
    if (!segment) return;
    setView("scene");
    if (paintMode === "off") setPaintMode("inputs");
    clock.setSpeed(0.25);
    clock.setLoop(segment);
    clock.seek(segment.start);
    clock.play();
    stage.current?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const tag = (e.target as HTMLElement).tagName;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === " " && tag !== "BUTTON" && tag !== "SELECT" && (e.target as HTMLInputElement).type !== "checkbox") {
      e.preventDefault();
      clock.toggle();
    } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && tag !== "SELECT" && tag !== "INPUT") {
      e.preventDefault();
      clock.seek(clock.t + (e.key === "ArrowRight" ? 1000 : -1000));
    } else if (tag !== "SELECT" && view === "scene") {
      const mode = CAMERA_MODES.find((m) => CAMERAS[m].key === e.key);
      if (mode) setCamera(mode);
      else if (e.key === "f" || e.key === "F") toggleFull?.();
      else if ((e.key === "x" || e.key === "X") && second) setFocus((f) => (f === "a" ? "b" : "a"));
    }
  };

  const scene = view === "scene";
  const cameraButtons = (
    <div role="group" aria-label="Camera" className="flex gap-2 overflow-x-auto pb-1">
      {CAMERA_MODES.map((m) => (
        <button
          key={m} type="button" aria-pressed={camera === m} title={`Key ${CAMERAS[m].key}`} disabled={split && m === "free"}
          onClick={() => (camera === m && m === "free" ? setResetKey((k) => k + 1) : setCamera(m))} className={cn(chip(camera === m), "shrink-0 disabled:opacity-40")}
        >
          {camera === m && m === "free" ? "Reset free view" : CAMERAS[m].name}
        </button>
      ))}
    </div>
  );

  return (
    <div role="group" aria-label="Lap replay" tabIndex={0} onKeyDown={onKeyDown} className="space-y-6 rounded-[14px] outline-none focus-visible:ring-2 focus-visible:ring-team">
      {compare.truncated || compare.quality === "degraded" ? (
        <p role="note" className="text-[15px] text-timing-yellow">
          {compare.truncated ? "These laps differ in length, so the comparison is scaled to the shorter one. " : ""}
          {compare.quality === "degraded" ? "Some telemetry samples were missing and have been filled in." : ""}
        </p>
      ) : null}
      {place && typeof place !== "string" ? <PlaceWarnings names={names} paths={[place.a, second ? place.b : null]} missingB={second !== null && place.b === null} /> : null}

      <div ref={stage} className={cn("bg-carbon-950", full ? "flex h-full flex-col gap-3 overflow-y-auto p-3" : "space-y-4 scroll-mt-4")}>
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label="View" className="flex gap-2">
            {(Object.keys(VIEWS) as View[]).filter((v) => v !== "charts" || second).map((v) => (
              <button key={v} type="button" aria-pressed={view === v} disabled={v === "scene" && no3d !== null} onClick={() => setView(v)} className={cn(chip(view === v), "disabled:opacity-40")}>
                {VIEWS[v]}
              </button>
            ))}
          </div>
          {no3d ? <p role="note" className="text-sm text-carbon-500">No 3D view: {no3d}</p> : null}
        </div>

        {scene ? (
          <div className={cn("relative overflow-hidden rounded-[14px] bg-carbon-900", full ? "min-h-0 flex-1" : "h-[62svh] min-h-[380px] max-h-[760px]")}>
            {model ? (
              <>
                <ReplayScene
                  className="absolute inset-0" label={`3D replay of ${first.name}${second ? ` and ${second.name}` : ""}, ${CAMERAS[camera].name.toLowerCase()} camera`}
                  engine={model.engine} clock={clock} playing={playing} looks={looks} show={show} sync={sync} spacing={spacing}
                  camera={camera} focus={second ? focus : "a"} split={split && second !== null} paint={paint} reduced={reduced} resetKey={resetKey}
                />
                <Hud clock={clock} gapAt={gapAt} line={model.line} laps={model.laps} names={names} focus={second && focus === "b" ? 1 : 0} sync={sync} parts={hud} split={split && second !== null} />
              </>
            ) : (
              <p role="status" className="grid h-full place-items-center p-6 text-carbon-200">Rebuilding the circuit from this session&apos;s laps</p>
            )}
          </div>
        ) : view === "map" ? (
          <div className="flex justify-center rounded-[14px] bg-carbon-800 p-5 md:p-6">
            <LiveMap clock={clock} compare={compare} track={track} names={names} />
          </div>
        ) : null}

        <Transport
          clock={clock} compare={compare} gapAt={gapAt} labels={[first.label, second?.label ?? null]} segments={segments}
          extra={toggleFull ? <button type="button" onClick={toggleFull} className={chip(full)}>{full ? "Exit full screen" : "Full screen"}</button> : null}
        />
        {scene ? cameraButtons : null}
      </div>

      {scene ? (
        <SceneOptions>
          {second ? (
            <>
              <Choice label="Follow" value={focus} onChange={(v) => setFocus(v as CarId)}>
                <option value="a">{first.label}</option>
                <option value="b">{second.label}</option>
              </Choice>
              <Choice label="Line up by" value={sync} onChange={(v) => setSync(v as SyncMode)}>
                <option value="time">Time</option>
                <option value="distance">Distance</option>
              </Choice>
              <Choice label="Spacing" value={spacing} onChange={(v) => setSpacing(v as Spacing)}>
                <option value="apart">Side by side</option>
                <option value="line">Same line</option>
                <option value="measured">As measured</option>
              </Choice>
              {([["a", first], ["b", second]] as const).map(([id, e]) => (
                <Choice key={id} label={e.label} value={show[id]} onChange={(v) => setShow((s) => ({ ...s, [id]: v as Visibility }))}>
                  <option value="solid">Solid</option>
                  <option value="ghost">Ghost</option>
                  <option value="hidden">Hidden</option>
                </Choice>
              ))}
              <Tick label="Split screen" on={split} set={setSplit} />
            </>
          ) : null}
          <Choice label="Paint the road" value={paintMode} onChange={(v) => setPaintMode(v as PaintMode)}>
            <option value="off">Off</option>
            <option value="inputs">Pedals</option>
            {second ? <option value="gain">Who gains</option> : null}
          </Choice>
          <Choice label="Readouts" value={preset ?? "custom"} onChange={(v) => v !== "custom" && setHud(new Set(HUD_PRESETS[v as Preset]))}>
            <option value="hidden">Hidden</option>
            <option value="minimal">Minimal</option>
            <option value="standard">Standard</option>
            <option value="full">Full</option>
            {preset ? null : <option value="custom">Custom</option>}
          </Choice>
          <QualitySelect />
          <details className="w-full">
            <summary className="inline-flex min-h-11 cursor-pointer items-center text-[15px] text-carbon-200 underline underline-offset-4">Choose readouts one by one</summary>
            <div className="flex flex-wrap gap-x-5">
              {(Object.keys(HUD_PARTS) as HudPart[]).map((p) => (
                <Tick key={p} label={HUD_PARTS[p]} on={hud.has(p)} set={(on) => setHud((now) => new Set(on ? [...now, p] : [...now].filter((x) => x !== p)))} />
              ))}
            </div>
          </details>
          <Explain sync={sync} spacing={spacing} paint={paintMode} compared={second !== null} names={names} flat={model ? !model.line.hasElevation : false} place={circuitKind(model?.line.source.setting ?? null)} />
        </SceneOptions>
      ) : null}

      {second && view === "charts" ? <Comparison data={data} names={[first, second]} clock={clock} laps={model?.laps ?? null} /> : null}
      {second && model?.laps[1] && corners.length > 0 ? (
        <CornerPanel
          corners={corners} official={model.line.source.turns.length > 0} names={[first, second]} laps={model.laps as [ReplayLap, ReplayLap]} selected={corner} onSelect={setCorner}
          onWatch={watchCorner} canWatch={no3d === null}
        />
      ) : null}
      <p className="text-sm text-carbon-500">
        Space plays or pauses, arrow keys jump 1 s{scene ? `, 1 to 7 change camera${second ? ", X switches car" : ""}${toggleFull ? ", F fills the screen" : ""}` : ""}.
      </p>
    </div>
  );
}

const SceneOptions = ({ children }: { children: ReactNode }) => (
  <section aria-label="3D options" className="flex flex-wrap items-center gap-x-5 gap-y-3 rounded-[14px] bg-carbon-800 p-5 md:p-6">{children}</section>
);

function Tick({ label, on, set }: { label: string; on: boolean; set: (on: boolean) => void }) {
  return (
    <label className="flex min-h-11 items-center gap-2 text-[15px] text-carbon-200">
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} className="h-5 w-5 accent-carbon-50" />
      {label}
    </label>
  );
}

/** What is measured, what is worked out and what is only drawn. */
function Explain({ sync, spacing, paint, compared, names, flat, place }: { sync: SyncMode; spacing: Spacing; paint: PaintMode; compared: boolean; names: [Entry, Entry | null]; flat: boolean; place: string }) {
  return (
    <div className="w-full space-y-2 text-[15px] text-carbon-200">
      {compared ? (
        <p>
          {sync === "time"
            ? "Lined up by time: both cars left the start line together, so the space between them is the real gap at that moment."
            : `Lined up by distance: both cars are shown at the same place on the lap, each at its own time there. The clock is ${names[0].label}'s.`}{" "}
          {spacing === "apart" ? "They are drawn side by side only so you can see both." : spacing === "measured" ? "Sideways position comes from the feed, which is only good to a metre or two, so don't read racing lines into it." : ""}
        </p>
      ) : null}
      {paint === "inputs" ? <p>Road paint: green is full throttle, amber part throttle, red braking.{compared ? ` ${names[0].label} on the left, ${names[1]?.label} on the right.` : ""}</p> : null}
      {paint === "gain" ? <p>Road paint: each 100 m takes the colour of the car that was quicker through it.</p> : null}
      <details>
        <summary className="inline-flex min-h-11 cursor-pointer items-center underline underline-offset-4">What is real here?</summary>
        <ul className="max-w-3xl list-disc space-y-1.5 pl-5">
          <li><strong>Measured:</strong> speed, throttle, brake on or off, gear, engine speed and position, sampled about four times a second and joined smoothly.</li>
          <li><strong>Worked out:</strong> the circuit&apos;s shape{flat ? "" : ", its height"} and its corners, from where this session&apos;s cars drove. It is a driven line, not a survey{flat ? ". This session has no height data, so the road is flat" : ""}.</li>
          <li><strong>Estimated:</strong> how far the front wheels turn and how the car leans, from the bend of the road and the change in speed.</li>
          <li><strong>Only drawn:</strong> road width, kerbs, barriers, signs, ground and any buildings. They suit {place} and copy nothing real. The car is a 2022-style model used for every team, and the point where the shift lights come on is ours.</li>
        </ul>
      </details>
    </div>
  );
}

function PlaceWarnings({ names, paths, missingB }: { names: [Entry, Entry | null]; paths: [{ complete: boolean; start_ok: boolean; start_offset_m: number }, { complete: boolean; start_ok: boolean; start_offset_m: number } | null]; missingB: boolean }) {
  const notes = paths.flatMap((p, i) => {
    const name = names[i]?.label;
    if (!p || !name) return [];
    return [
      ...(p.start_ok ? [] : [`${name}'s lap starts about ${Math.abs(Math.round(p.start_offset_m))} m from the line in the feed, so gaps on this pair are off by a similar amount.`]),
      ...(p.complete ? [] : [`${name}'s position data doesn't cover the whole lap.`]),
    ];
  });
  if (missingB) notes.push("The second car's position couldn't be worked out, so only the first is shown in 3D.");
  return notes.length > 0 ? <p role="note" className="text-[15px] text-timing-yellow">{notes.join(" ")}</p> : null;
}

function LiveMap({ clock, compare, track, names }: { clock: ReplayClock; compare: Extract<ReplayLoad, { kind: "ready" }>["compare"]; track: { x: number[]; y: number[] }; names: [Entry, Entry | null] }) {
  const t = useClockTime(clock) / 1000;
  // The track comes on lap a's own grid; stretch it onto the compare grid so one index means one place.
  const n = compare.distance_m.length;
  const x = useMemo(() => resample(track.x, n), [track.x, n]);
  const y = useMemo(() => resample(track.y, n), [track.y, n]);
  const [a, b] = names;
  const colors = useMemo((): [string, string] => [a.color, b?.color ?? a.color], [a.color, b?.color]);
  return (
    <TrackMap
      x={x} y={y} colorBy="driver" colors={colors} {...(b ? { values: compare.delta_s } : {})}
      cars={[
        { index: indexAtValue(compare.a.time_s, t), color: colors[0], label: a.label },
        ...(b ? [{ index: indexAtValue(compare.b.time_s, t), color: colors[1], label: b.label }] : []),
      ]}
    />
  );
}

/** The telemetry charts, tied to the replay clock. Dragging any of them moves the cars. */
function Comparison({ data, names, clock, laps }: { laps: [ReplayLap, ReplayLap | null] | null; data: Extract<ReplayLoad, { kind: "ready" }>; names: [Entry, Entry]; clock: ReplayClock }) {
  const { compare } = data;
  const syncKey = `replay:${data.a.driver}:${data.a.lap}|${data.b?.driver}:${data.b?.lap}`;
  const [a, b] = names;
  const colors = useMemo((): [string, string] => [a.color, b.color], [a.color, b.color]);
  const labels = useMemo((): [string, string] => [a.label, b.label], [a.label, b.label]);
  // The same gap the cars show, so the chart and the picture never disagree.
  const delta = useMemo(() => {
    const [la, lb] = laps ?? [];
    return la && lb ? compare.a.time_s.map((t) => Math.round((lb.timeAtProgress(la.progressAt(t)) - t) * 1000) / 1000) : compare.delta_s;
  }, [laps, compare]);
  const playhead = useMemo((): Playhead => ({
    index: () => indexAtValue(compare.a.time_s, clock.t / 1000),
    subscribe: (fn) => clock.subscribeFrame(fn),
    seek: (i) => {
      clock.pause();
      clock.seek(valueAt(compare.a.time_s, i) * 1000);
    },
  }), [clock, compare]);
  return (
    <section aria-label="Telemetry comparison" className="space-y-6 rounded-[14px] bg-carbon-800 p-5 md:p-6">
      <p className="text-[15px] text-carbon-200">The yellow line is where the replay is. Drag any chart to move the cars there.</p>
      {a.lap && b.lap ? <SectorBars a={a.lap} b={b.lap} /> : null}
      <DeltaChart delta={delta} distance={compare.distance_m} syncKey={syncKey} colors={colors} labels={labels} playhead={playhead} />
      {CHANNELS.map((c) => <TraceChart key={c} channel={c} data={compare} syncKey={syncKey} colors={colors} labels={labels} playhead={playhead} />)}
    </section>
  );
}
