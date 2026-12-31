"use client";

import { addAfterEffect, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useSyncExternalStore } from "react";
import { countCars, estimateMemory, FRAME_GROUPS_MS, FrameStats, GpuTimer, heapMb, measured, modelDownloads, type PerfReport } from "./diagnostics";
import { FramePace } from "./frame-pace";
import { gpuName, useQuality } from "./use-quality";

const probes = new Map<string, { read: () => PerfReport; reset: () => void }>();
const listeners = new Set<() => void>();
let shown: PerfReport[] = [];

function refresh() {
  shown = [...probes.values()].map((p) => p.read());
  for (const l of listeners) l();
}

/** Measures the scene it sits in. Goes inside the canvas. */
export function Probe({ label }: { label: string }) {
  const { gl, scene, size } = useThree();
  const quality = useQuality();
  const tools = useMemo(() => ({ pace: new FramePace(), frames: new FrameStats(), cpu: new FrameStats(), gpu: new FrameStats(), timer: new GpuTimer(gl), began: 0, calls: 0, triangles: 0 }), [gl]);

  // Before anything else in the frame: what the last one drew, all its passes together.
  useFrame(() => {
    if (gl.info.render.calls > 0) {
      tools.calls = gl.info.render.calls;
      tools.triangles = gl.info.render.triangles;
    }
    gl.info.reset();
    const ms = tools.pace.frame();
    if (ms !== null) tools.frames.add(ms);
    for (const t of tools.timer.collect()) tools.gpu.add(t);
    tools.timer.start();
    tools.began = performance.now();
  }, -1000);

  useEffect(() => {
    gl.info.autoReset = false;
    const stop = addAfterEffect(() => {
      if (!tools.began) return;
      tools.timer.stop();
      tools.cpu.add(performance.now() - tools.began);
      tools.began = 0;
    });
    const pair = (s: FrameStats) => {
      const r = s.read();
      return r && { median: r.frame_ms.median, p95: r.frame_ms.p95 };
    };
    const id = `${label} ${Math.random()}`;
    probes.set(id, {
      reset: () => [tools.frames, tools.cpu, tools.gpu].forEach((s) => s.clear()),
      read: () => ({
        scene: label,
        gpu: gpuName() ?? "unknown",
        frames: tools.frames.read(),
        gpu_ms: pair(tools.gpu),
        cpu_ms: pair(tools.cpu),
        draw_calls: tools.calls,
        triangles: tools.triangles,
        geometries: gl.info.memory.geometries,
        textures: gl.info.memory.textures,
        programs: gl.info.programs?.length ?? 0,
        cars: countCars(scene),
        quality: quality.tier,
        device_pixel_ratio: window.devicePixelRatio,
        drawn_at: [gl.domElement.width, gl.domElement.height],
        shown_at: [Math.round(size.width), Math.round(size.height)],
        models: modelDownloads(),
        model_prepare_ms: measured("f1:car-model"),
        scene_ready_ms: measured("f1:scene-ready"),
        js_heap_mb: heapMb(),
        estimated_gpu_memory_mb: estimateMemory(scene),
      }),
    });
    window.__f1perf ??= { read: () => [...probes.values()].map((p) => p.read()), reset: () => probes.forEach((p) => p.reset()) };
    const timer = setInterval(refresh, 500);
    return () => {
      clearInterval(timer);
      stop();
      tools.timer.dispose();
      gl.info.autoReset = true;
      probes.delete(id);
      if (probes.size === 0) delete window.__f1perf;
    };
  }, [gl, scene, size, label, quality.tier, tools]);
  return null;
}

const num = (v: number, digits = 1) => v.toFixed(digits);

/** The readings of one scene, laid over it. */
export function PerfPanel({ label }: { label: string }) {
  const all = useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => shown, () => shown);
  const r = all.find((x) => x.scene === label);
  if (!r) return null;
  const f = r.frames;
  const rows: [string, string][] = [
    ["Frames a second", f ? `${num(f.average_fps, 0)} average, ${num(f.low_1pct_fps, 0)} in the slowest 1%` : "drawing only on change"],
    ["Frame time", f ? `${num(f.frame_ms.median)} ms median, ${num(f.frame_ms.p95)} p95, ${num(f.frame_ms.worst, 0)} worst` : "none yet"],
    ["Our code", r.cpu_ms ? `${num(r.cpu_ms.median)} ms, ${num(r.cpu_ms.p95)} p95` : "none yet"],
    ["GPU", r.gpu_ms ? `${num(r.gpu_ms.median)} ms, ${num(r.gpu_ms.p95)} p95` : "not reported by this browser"],
    ["Draw calls", String(r.draw_calls)],
    ["Triangles", r.triangles.toLocaleString("en-GB")],
    ["In memory", `${r.geometries} geometries, ${r.textures} textures, ${r.programs} shaders`],
    ["GPU memory", `about ${num(r.estimated_gpu_memory_mb)} MB (estimate)`],
    ["Cars", `${r.cars.count} (${Object.entries(r.cars.detail).map(([k, n]) => `${n} ${k}`).join(", ") || "none"})`],
    ["Quality", r.quality],
    ["Resolution", `${r.drawn_at.join(" x ")} for ${r.shown_at.join(" x ")}, screen ratio ${num(r.device_pixel_ratio)}`],
    ["Models", r.models.map((m) => `${m.file} ${num(m.kb, 0)} KB, ${m.from_cache ? "cached" : `${num(m.download_ms, 0)} ms`}`).join("; ") || "none"],
    ["Model prepared in", r.model_prepare_ms === null ? "unknown" : `${num(r.model_prepare_ms, 0)} ms`],
    ["First picture after", r.scene_ready_ms === null ? "unknown" : `${num(r.scene_ready_ms, 0)} ms`],
    ["JavaScript memory", r.js_heap_mb === null ? "not reported by this browser" : `${num(r.js_heap_mb, 0)} MB`],
    ["Renderer", r.gpu],
  ];
  return (
    <details open data-perf-panel className="absolute left-2 top-2 z-10 max-w-[min(420px,calc(100%-16px))] rounded-lg bg-carbon-950/90 p-3 text-xs text-carbon-50">
      <summary className="cursor-pointer font-semibold">Performance</summary>
      <table className="mt-2 w-full tabular-nums">
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}><th scope="row" className="pr-3 text-left align-top font-normal text-carbon-200">{k}</th><td className="break-words">{v}</td></tr>
          ))}
        </tbody>
      </table>
      {f ? (
        <div role="img" aria-label={`Share of frames by time: ${f.distribution.map((d, i) => `${FRAME_GROUPS_MS[i] ? `up to ${FRAME_GROUPS_MS[i]}` : "slower"}: ${Math.round(d * 100)}%`).join(", ")}`} className="mt-2 flex h-10 items-end gap-1">
          {f.distribution.map((d, i) => (
            <div key={i} className="flex-1 text-center text-[10px] text-carbon-200">
              <div className="bg-carbon-50" style={{ height: `${Math.max(1, d * 24)}px` }} />
              {FRAME_GROUPS_MS[i] ? `≤${FRAME_GROUPS_MS[i]}` : "more"}
            </div>
          ))}
        </div>
      ) : null}
      <div className="mt-2 flex gap-2">
        <button type="button" className="min-h-8 rounded bg-carbon-700 px-2" onClick={() => window.__f1perf?.reset()}>Start again</button>
        <button type="button" className="min-h-8 rounded bg-carbon-700 px-2" onClick={() => void navigator.clipboard?.writeText(JSON.stringify(window.__f1perf?.read(), null, 2))}>Copy as JSON</button>
      </div>
    </details>
  );
}
