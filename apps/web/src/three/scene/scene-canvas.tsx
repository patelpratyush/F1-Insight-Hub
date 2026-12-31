"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Component, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { NeutralToneMapping, PCFShadowMap, type WebGLRenderer } from "three";
import { cn } from "@f1/ui";
import { perfWanted } from "./diagnostics";
import { FramePace } from "./frame-pace";
import { FrameWatch } from "./quality";
import { QualityContext, useQualityState } from "./use-quality";

const never = () => () => {};

class Boundary extends Component<{ onError: (e: Error) => void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override componentDidCatch(error: Error) {
    this.props.onError(error);
  }
  override render() {
    return this.state.failed ? null : this.props.children;
  }
}

function Watch({ onSlow }: { onSlow: () => void }) {
  const watch = useRef<{ pace: FramePace; frames: FrameWatch } | null>(null);
  useFrame(() => {
    const { pace, frames } = (watch.current ??= { pace: new FramePace(), frames: new FrameWatch() });
    const ms = pace.frame();
    if (ms !== null && frames.sample(ms)) onSlow();
  });
  return null;
}

function Redraw({ on }: { on: unknown }) {
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => invalidate(), [on, invalidate]);
  return null;
}

/** Tells the page when real pixels are up: the first frame drawn after every asset has arrived. */
function Arrived({ since, onArrive }: { since: number; onArrive: () => void }) {
  const done = useRef(false);
  useFrame(() => {
    if (done.current) return;
    done.current = true;
    performance.measure?.("f1:scene-ready", { start: since });
    onArrive();
  });
  return null;
}

const Probe = lazy(() => import("./diagnostics-panel").then((m) => ({ default: m.Probe })));
const PerfPanel = lazy(() => import("./diagnostics-panel").then((m) => ({ default: m.PerfPanel })));

type Problem = "unsupported" | "lost" | "failed";
const MESSAGE: Record<Problem, string> = {
  unsupported: "This browser can't draw 3D graphics, so this view isn't available. Everything else on the page still works.",
  lost: "The browser stopped 3D graphics to free up memory.",
  failed: "The 3D view couldn't load.",
};

export interface SceneCanvasProps {
  /** What the picture shows, for people who can't see it. */
  label: string;
  /** Draw continuously. When false a frame is drawn only when something changes. */
  animate: boolean;
  camera: { position: [number, number, number]; fov: number; near?: number; far?: number };
  className?: string;
  /** Shown instead of the scene when 3D can't run: the 2D way to get the same information. */
  fallback?: ReactNode;
  exposure?: number;
  loadingLabel?: string;
  children: ReactNode;
  /** Page controls laid over the picture. */
  overlay?: ReactNode;
  /** The scene holds real buttons, so it can't be announced as one picture. */
  interactive?: boolean;
}

export function SceneCanvas({ label, animate, camera, className, fallback, exposure = 0.9, loadingLabel = "Loading 3D view", children, overlay, interactive = false }: SceneCanvasProps) {
  const quality = useQualityState();
  const host = useRef<HTMLDivElement>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [onScreen, setOnScreen] = useState(true);
  const [tabVisible, setTabVisible] = useState(true);
  const [born] = useState(() => (typeof performance === "undefined" ? 0 : performance.now()));
  const perf = useSyncExternalStore(never, perfWanted, () => false);
  const arrive = useCallback(() => setReady(true), []);
  const failed = useCallback((e: Error) => {
    console.error("3D scene failed", e);
    setProblem("failed");
  }, []);

  useEffect(() => {
    const el = host.current;
    const change = () => setTabVisible(!document.hidden);
    document.addEventListener("visibilitychange", change);
    const seen = el && typeof IntersectionObserver !== "undefined"
      ? new IntersectionObserver(([entry]) => setOnScreen(entry?.isIntersecting ?? true), { rootMargin: "120px" })
      : null;
    if (el) seen?.observe(el);
    return () => {
      document.removeEventListener("visibilitychange", change);
      seen?.disconnect();
    };
  }, []);

  const { settings, scale } = quality;
  const dpr = useMemo(() => (typeof window === "undefined" ? 1 : Math.min(window.devicePixelRatio, settings.maxDpr) * scale), [settings, scale]);
  const shown: Problem | null = quality.supported === false ? "unsupported" : problem;
  const awake = onScreen && tabVisible;

  const created = useCallback(({ gl }: { gl: WebGLRenderer }) => {
    gl.domElement.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      setProblem("lost");
    });
  }, []);

  return (
    <div ref={host} data-scene={shown ?? (ready ? "ready" : "loading")} data-quality={settings.tier} className={cn("relative overflow-hidden", className)}>
      {shown ? (
        <div role="status" className="flex h-full min-h-60 flex-col items-center justify-center gap-4 p-6 text-center">
          <p className="max-w-md text-carbon-200">{MESSAGE[shown]}</p>
          {fallback}
          {shown !== "unsupported" ? (
            <button
              type="button"
              className="min-h-11 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950"
              onClick={() => {
                setProblem(null);
                setReady(false);
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </button>
          ) : null}
        </div>
      ) : quality.supported ? (
        <>
          <Boundary key={attempt} onError={failed}>
            <div role={interactive ? "group" : "img"} aria-label={label} className="absolute inset-0">
              <Canvas
                key={settings.antialias ? "aa" : "no-aa"} // antialiasing is fixed when the context is made
                frameloop={!awake ? "never" : animate ? "always" : "demand"}
                dpr={dpr}
                shadows={settings.shadowMap ? { type: PCFShadowMap } : false}
                camera={{ near: 0.05, far: 80, ...camera }}
                gl={{ antialias: settings.antialias, powerPreference: "high-performance", toneMapping: NeutralToneMapping, toneMappingExposure: exposure }}
                onCreated={created}
              >
                <QualityContext value={settings}>
                  <Boundary onError={failed}>
                    <Suspense fallback={null}>
                      {children}
                      <Arrived since={born} onArrive={arrive} />
                    </Suspense>
                  </Boundary>
                  <Watch onSlow={quality.slowDown} />
                  {perf ? <Suspense fallback={null}><Probe label={label} /></Suspense> : null}
                  <Redraw on={awake} />
                </QualityContext>
              </Canvas>
            </div>
          </Boundary>
          {!ready ? (
            <p role="status" className="pointer-events-none absolute inset-x-0 bottom-0 p-4 text-center text-sm text-carbon-500">{loadingLabel}</p>
          ) : null}
        </>
      ) : null}
      {shown ? null : overlay}
      {perf && !shown ? <Suspense fallback={null}><PerfPanel label={label} /></Suspense> : null}
    </div>
  );
}
