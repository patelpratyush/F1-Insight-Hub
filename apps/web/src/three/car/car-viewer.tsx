"use client";

import { CameraControls, Html } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Vector3 } from "three";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { SceneCanvas } from "../scene/scene-canvas";
import type { StudioTone } from "../scene/environment";
import { Studio } from "../scene/studio";
import { useQuality } from "../scene/use-quality";
import { restingState, type CarDetail, type Compound, type Livery } from "../types";
import type { CarInstance, PartLook } from "./car-instance";
import { F1Car } from "./f1-car";

export interface View {
  camera: [number, number, number];
  target: [number, number, number];
}

export interface Dot {
  id: string;
  name: string;
  at: [number, number, number];
  facing: [number, number, number];
}

export interface Highlight {
  parts: readonly string[];
  at: [number, number, number];
  radius: number;
}

export interface CarViewerProps {
  livery: Livery;
  number: number | null;
  code: string;
  compound: Compound | null;
  tone?: StudioTone;
  /** The camera glides here whenever this object changes. */
  view: View;
  looks?: ((part: string) => PartLook) | undefined;
  wireframe?: boolean;
  exploded?: boolean;
  flapOpen?: boolean;
  highlight?: Highlight | null;
  /** Overrides the quality tier's level of detail; the power unit only exists in the full model. */
  detail?: CarDetail | undefined;
  dots?: readonly Dot[];
  activeDot?: string | null;
  onDot?: (id: string) => void;
  animate?: boolean;
  label: string;
  className?: string;
  fallback?: ReactNode;
  overlay?: ReactNode;
  children?: ReactNode;
}

/** One car in the studio that can be turned, zoomed and taken apart. */
export function CarViewer({ label, className, fallback, overlay, view, animate = false, ...scene }: CarViewerProps) {
  return (
    <SceneCanvas
      label={label} animate={animate} camera={{ position: view.camera, fov: 30 }} className={className ?? ""}
      fallback={fallback} overlay={overlay} loadingLabel="Rolling the car out" interactive
    >
      <Scene view={view} {...scene} />
    </SceneCanvas>
  );
}

function Scene({
  livery, number, code, compound, tone = "dark", view, looks, wireframe = false, exploded = false, flapOpen = false,
  highlight = null, detail: wanted, dots, activeDot = null, onDot, children,
}: Omit<CarViewerProps, "label" | "className" | "fallback" | "overlay" | "animate">) {
  const quality = useQuality();
  const detail = wanted ?? quality.detail;
  const reduced = useReducedMotion();
  const invalidate = useThree((s) => s.invalidate);
  const controls = useRef<CameraControls>(null);
  const [car, setCar] = useState<CarInstance | null>(null);
  const ready = useCallback((c: CarInstance) => setCar(c), []);
  const state = useRef(restingState());
  const apart = useRef(0);

  useEffect(() => {
    car?.setLooks(looks ?? ((p) => (p.startsWith("pu_") && !exploded ? "hidden" : "normal")), wireframe);
    car?.highlight(highlight?.parts ?? [], highlight ?? undefined);
    invalidate();
  }, [car, looks, wireframe, highlight, exploded, invalidate]);

  // Views are framed for a wide panel: stand further back when it is narrow, so the car still fits.
  const back = useThree((s) => Math.round(Math.min(2.4, Math.max(1, 1.35 / (s.size.width / Math.max(1, s.size.height)))) * 20) / 20);
  useEffect(() => {
    const [x, y, z] = view.camera;
    const [tx, ty, tz] = view.target;
    void controls.current?.setLookAt(tx + (x - tx) * back, ty + (y - ty) * back, tz + (z - tz) * back, tx, ty, tz, !reduced);
    invalidate();
  }, [view, back, reduced, invalidate]);

  useEffect(() => invalidate(), [exploded, flapOpen, invalidate]);

  useFrame((_, dt) => {
    if (!car) return;
    // Runs on demand: keep asking for frames only while something is still moving.
    const ease = reduced ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 7);
    const s = state.current;
    const goal = exploded ? 1 : 0;
    const flap = flapOpen ? 1 : 0;
    const moving = Math.abs(goal - apart.current) > 0.001 || Math.abs(flap - s.rear_flap) > 0.001;
    apart.current = moving ? apart.current + (goal - apart.current) * ease : goal;
    s.rear_flap = moving ? s.rear_flap + (flap - s.rear_flap) * ease : flap;
    car.explode(apart.current);
    car.root.position.y = apart.current * 0.5;
    car.apply(s);
    if (moving) invalidate();
  });

  return (
    <>
      <Studio tone={tone} extent={exploded ? 5 : 3.6} />
      <F1Car livery={livery} number={number} code={code} compound={compound} detail={detail} onReady={ready} contactShadow={!exploded} />
      {children}
      {dots && !exploded ? <Dots dots={dots} active={activeDot} {...(onDot ? { onDot } : {})} /> : null}
      <CameraControls
        ref={controls} minDistance={1.1} maxDistance={22} maxPolarAngle={Math.PI / 2 - 0.03} smoothTime={0.32} draggingSmoothTime={0.1}
        truckSpeed={0.6} dollySpeed={0.6}
      />
    </>
  );
}

/** Pointer shortcuts to the parts. The page lists the same parts as ordinary buttons for everyone else. */
function Dots({ dots, active, onDot }: { dots: readonly Dot[]; active: string | null; onDot?: (id: string) => void }) {
  const refs = useRef(new Map<string, HTMLButtonElement>());
  const camera = useThree((s) => s.camera);
  const vectors = useMemo(() => dots.map((d) => ({ id: d.id, at: new Vector3(...d.at), facing: new Vector3(...d.facing).normalize() })), [dots]);
  const toCamera = useMemo(() => new Vector3(), []);
  useFrame(() => {
    for (const d of vectors) {
      const el = refs.current.get(d.id);
      if (!el) continue;
      const seen = toCamera.copy(camera.position).sub(d.at).normalize().dot(d.facing);
      const o = d.id === active ? 1 : Math.max(0, Math.min(1, seen * 4 + 0.4));
      el.style.opacity = o.toFixed(2);
      el.style.pointerEvents = o > 0.4 ? "auto" : "none";
    }
  });
  return dots.map((d) => (
    <Html key={d.id} position={d.at} center zIndexRange={[5, 0]}>
      <button
        type="button" tabIndex={-1} aria-hidden="true" title={d.name}
        ref={(el) => {
          if (el) refs.current.set(d.id, el);
          else refs.current.delete(d.id);
        }}
        onClick={() => onDot?.(d.id)}
        className="group grid size-9 place-items-center"
      >
        <span className={`block rounded-full border-2 border-carbon-950 transition-[width,height] ${d.id === active ? "size-4 bg-timing-yellow" : "size-3 bg-carbon-50 group-hover:size-4 group-hover:bg-timing-yellow"}`} />
      </button>
    </Html>
  ));
}
