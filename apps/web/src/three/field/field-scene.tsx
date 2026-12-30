"use client";

import { CameraControls } from "@react-three/drei";
import { useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { use, useEffect, useMemo, useRef, useState } from "react";
import {
  CanvasTexture, Color, InstancedMesh, LinearFilter, Matrix4, Mesh, MeshBasicMaterial, PlaneGeometry, Quaternion, RingGeometry, Sprite, SpriteMaterial,
  SRGBColorSpace, Vector3,
} from "three";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { shade } from "../car/contact-shadow";
import { loadCar } from "../car/car-model";
import { studioEnvironment } from "../scene/environment";
import { SceneCanvas } from "../scene/scene-canvas";
import { FieldMesh, type FieldCar } from "./field-mesh";
import { between, fieldLength, slotAt, type Placing } from "./formation";

export interface FieldEntry extends FieldCar {
  ref: string;
  placing: Placing;
  /** Places gained (positive) or lost against the starting grid; null when there is nothing to compare. */
  change: number | null;
}

export type FieldView = "front" | "whole" | "car";

export interface FieldSceneProps {
  entries: readonly FieldEntry[];
  selected: string | null;
  onSelect: (ref: string) => void;
  view: FieldView;
  label: string;
  className?: string;
}

const MOVE_S = 2.2;
const BACKDROP = "#101216";

/** A whole field on its grid. Cars drive to their new places when the order changes. */
export function FieldScene({ label, className, ...scene }: FieldSceneProps) {
  return (
    <SceneCanvas label={label} animate={false} className={className ?? ""} camera={{ position: [10, 3.4, 8], fov: 28, near: 0.3, far: 260 }} loadingLabel="Bringing the cars to the grid"
      fallback={<p className="text-carbon-200">The table has the same numbers.</p>}
    >
      <World {...scene} />
    </SceneCanvas>
  );
}

function World({ entries, selected, onSelect, view }: Omit<FieldSceneProps, "label" | "className">) {
  const template = use(loadCar("grid"));
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const invalidate = useThree((s) => s.invalidate);
  const reduced = useReducedMotion();
  const n = entries.length;
  const tall = useThree((s) => s.size.width / Math.max(1, s.size.height) < 1.2);

  // The cars themselves only change with the race; their order changes far more often.
  const cast = entries.map((e) => `${e.ref}/${e.number}/${e.code}/${e.livery.primary}`).join();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `cast` stands for everything the cars are made from
  const field = useMemo(() => new FieldMesh(template, entries), [template, cast]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const tags = useMemo(() => entries.map((e) => new Tag(e.code, e.livery.primary)), [cast]);
  const shadows = useMemo(() => {
    const m = new InstancedMesh(
      new PlaneGeometry(7.2, 3.4).rotateX(-Math.PI / 2),
      new MeshBasicMaterial({ color: "#000", alphaMap: shade(), transparent: true, opacity: 0.92, depthWrite: false, toneMapped: false }),
      n,
    );
    m.frustumCulled = false;
    m.renderOrder = -1;
    return m;
  }, [n]);
  const ring = useMemo(
    () => new Mesh(new RingGeometry(3.05, 3.17, 72).rotateX(-Math.PI / 2), new MeshBasicMaterial({ color: "#ffd12e", toneMapped: false })),
    [],
  );
  useEffect(() => () => field.dispose(), [field]);
  useEffect(() => () => tags.forEach((t) => t.dispose()), [tags]);
  useEffect(() => () => {
    shadows.geometry.dispose();
    shadows.material.dispose();
    shadows.dispose();
  }, [shadows]);
  useEffect(() => () => {
    ring.geometry.dispose();
    ring.material.dispose();
  }, [ring]);
  useEffect(() => {
    let live = true;
    void document.fonts?.ready.then(() => {
      if (!live) return;
      field.redrawDecals();
      tags.forEach((t) => t.redraw());
      invalidate();
    });
    return () => {
      live = false;
    };
  }, [field, tags, invalidate]);

  useEffect(() => {
    const target = studioEnvironment(gl, "dark");
    scene.environment = target.texture;
    scene.environmentIntensity = 0.75;
    scene.background = new Color(BACKDROP);
    invalidate();
    return () => {
      scene.environment = null;
      scene.background = null;
      target.dispose();
    };
  }, [gl, scene, invalidate]);

  /** Where each car was when the order last changed, and how far through the change we are. */
  const from = useRef<number[]>([]);
  const to = useRef<number[]>([]);
  const t = useRef(1);
  const at = useRef<Vector3[]>([]);
  const order = entries.map((e) => e.placing.slot).join();
  useEffect(() => {
    const next = entries.map((e) => e.placing.slot);
    const fresh = to.current.length !== next.length || reduced;
    from.current = fresh ? next : to.current;
    to.current = next;
    t.current = fresh ? 1 : 0;
    invalidate();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- a new order is what starts the move
  }, [order, cast, reduced, invalidate]);
  useEffect(() => {
    entries.forEach((e, i) => {
      field.setLight(i, e.placing.out ? 0.22 : 1);
      tags[i]?.show(e.placing.out ? "Out" : `P${e.placing.slot + 1}`, e.change);
    });
    invalidate();
  }, [entries, field, tags, invalidate]);

  const chosen = entries.findIndex((e) => e.ref === selected);
  const size = useRef(1);
  const scratch = useMemo(() => ({ m: new Matrix4(), q: new Quaternion(), one: new Vector3(1, 1, 1), p: new Vector3() }), []);
  useFrame((_, dt) => {
    const moving = t.current < 1;
    if (moving) t.current = Math.min(1, t.current + Math.min(dt, 0.05) / MOVE_S);
    const goal = view === "whole" ? (tall ? 10 : 4.5) : 1.35;
    if (Math.abs(size.current - goal) > 0.01) {
      size.current += (goal - size.current) * (reduced ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 6));
      invalidate();
    }
    for (let i = 0; i < n; i++) {
      const place = between(from.current[i] ?? 0, to.current[i] ?? 0, t.current);
      const p = (at.current[i] ??= new Vector3());
      p.set(place.x, 0, place.z);
      field.mesh.setMatrixAt(i, scratch.m.compose(p, scratch.q, scratch.one));
      shadows.setMatrixAt(i, scratch.m.compose(scratch.p.copy(p).setX(p.x - 0.465).setY(0.008), scratch.q, scratch.one));
      const tag = tags[i];
      if (tag) {
        tag.sprite.position.set(p.x - 0.4, (view === "whole" ? 0.2 : 1.25 + size.current * 0.3), p.z + (view === "whole" ? Math.sign(place.z) * size.current * 0.92 : 0));
        tag.sprite.scale.set(size.current * 1.6, size.current * 0.5, 1);
      }
    }
    field.mesh.instanceMatrix.needsUpdate = true;
    shadows.instanceMatrix.needsUpdate = true;
    ring.visible = chosen >= 0;
    if (chosen >= 0) ring.position.copy(at.current[chosen]!).setY(0.02).setX(at.current[chosen]!.x - 0.45);
    if (moving) invalidate();
  });

  return (
    <>
      <fog attach="fog" args={[BACKDROP, view === "whole" ? 150 : 26, view === "whole" ? 320 : 92]} />
      <directionalLight color="#fffaf2" intensity={1.6} position={[12, 20, 14]} />
      <directionalLight color="#e8f4ff" intensity={1.2} position={[-16, 12, -20]} />
      <primitive object={field.mesh} />
      <primitive object={shadows} />
      <primitive object={ring} />
      {tags.map((tag, i) => <primitive key={i} object={tag.sprite} />)}
      <Tarmac slots={n} />
      <Picker entries={entries} at={at} onSelect={onSelect} order={order} />
      <Lens view={view} slots={n} focus={chosen >= 0 ? entries[chosen]!.placing.slot : 0} reduced={reduced} />
    </>
  );
}

/** Boxes you can click, moved with the cars. Testing eleven thousand triangles a car would be waste. */
function Picker({ entries, at, onSelect, order }: { entries: readonly FieldEntry[]; at: React.RefObject<Vector3[]>; onSelect: (ref: string) => void; order: string }) {
  const gl = useThree((s) => s.gl);
  const boxes = useRef<Map<string, Mesh>>(new Map());
  const [hot, setHot] = useState(false);
  useEffect(() => {
    gl.domElement.style.cursor = hot ? "pointer" : "";
  }, [gl, hot]);
  useFrame(() => {
    entries.forEach((e, i) => {
      const p = at.current[i];
      if (p) boxes.current.get(e.ref)?.position.set(p.x - 0.45, 0.5, p.z);
    });
  });
  return entries.map((e) => (
    <mesh
      key={`${e.ref}${order.length}`} visible={false}
      ref={(m) => {
        if (m) boxes.current.set(e.ref, m);
        else boxes.current.delete(e.ref);
      }}
      onClick={(ev: ThreeEvent<MouseEvent>) => {
        ev.stopPropagation();
        if (ev.delta < 6) onSelect(e.ref);
      }}
      onPointerOver={() => setHot(true)} onPointerOut={() => setHot(false)}
    >
      <boxGeometry args={[5.7, 1.2, 2]} />
    </mesh>
  ));
}

/** Tarmac with a painted box per slot. */
function Tarmac({ slots }: { slots: number }) {
  const length = fieldLength(slots) + 40;
  const lines = useMemo(() => {
    const m = new InstancedMesh(new PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new MeshBasicMaterial({ color: "#9da2ab", transparent: true, opacity: 0.8, depthWrite: false }), slots * 3);
    const q = new Quaternion();
    const matrix = new Matrix4();
    for (let i = 0; i < slots; i++) {
      const { x, z } = slotAt(i);
      // A bar across the nose and a short return down each side, as on a real grid.
      m.setMatrixAt(i * 3, matrix.compose(new Vector3(x + 2.72, 0.004, z), q, new Vector3(0.12, 1, 2.5)));
      for (const [k, side] of [[1, -1], [2, 1]] as const) m.setMatrixAt(i * 3 + k, matrix.compose(new Vector3(x + 2.3, 0.004, z + side * 1.19), q, new Vector3(0.85, 1, 0.12)));
    }
    m.frustumCulled = false;
    m.renderOrder = -2;
    return m;
  }, [slots]);
  useEffect(() => () => {
    lines.geometry.dispose();
    lines.material.dispose();
    lines.dispose();
  }, [lines]);
  return (
    <>
      {/* Painted in order without depth, so the layers can't flicker through each other from far away. */}
      <mesh rotation-x={-Math.PI / 2} position={[-fieldLength(slots) / 2, 0, 0]} renderOrder={-6}>
        <planeGeometry args={[length + 400, 400]} />
        <meshStandardMaterial color="#14161a" roughness={0.9} depthWrite={false} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[-fieldLength(slots) / 2, 0.001, 0]} renderOrder={-5}>
        <planeGeometry args={[length, 14]} />
        <meshStandardMaterial color="#25272c" roughness={0.72} depthWrite={false} />
      </mesh>
      {[-1, 1].map((side) => (
        <mesh key={side} rotation-x={-Math.PI / 2} position={[-fieldLength(slots) / 2, 0.003, side * 6.85]} renderOrder={-4}>
          <planeGeometry args={[length, 0.14]} />
          <meshBasicMaterial color="#9da2ab" depthWrite={false} />
        </mesh>
      ))}
      <primitive object={lines} />
    </>
  );
}

function Lens({ view, slots, focus, reduced }: { view: FieldView; slots: number; focus: number; reduced: boolean }) {
  const controls = useRef<CameraControls>(null);
  const invalidate = useThree((s) => s.invalidate);
  const aspect = useThree((s) => Math.round((s.size.width / Math.max(1, s.size.height)) * 10) / 10);
  const last = useRef(false);
  useEffect(() => {
    const c = controls.current;
    if (!c) return;
    const length = fieldLength(slots);
    const glide = last.current && !reduced;
    last.current = true;
    const back = Math.max(1, 1.5 / aspect);
    if (view === "whole") {
      const half = Math.tan((14 * Math.PI) / 180);
      if (aspect >= 1.2) {
        const d = (length / 2 + 7) / (half * aspect);
        void c.setLookAt(-length / 2, d * 0.93, d * 0.37, -length / 2, 0, 0, glide);
      } else {
        // On a tall screen the grid runs up the picture.
        const d = (length / 2 + 9) / half;
        void c.setLookAt(-length / 2 - d * 0.02, d, 0, -length / 2, 0, 0, glide);
      }
    } else {
      const { x, z } = slotAt(view === "front" ? 0 : focus);
      const tx = view === "front" ? x - 3.6 : x - 0.3;
      const tz = view === "front" ? 0 : z;
      const [dx, dy, dz] = view === "front" ? [13.2, 4.1, 7.6] : [8.2, 3.1, 6.6];
      void c.setLookAt(tx + dx * back, 0.4 + dy * back, tz + dz * back, tx, 0.35, tz, glide);
    }
    invalidate();
  }, [view, slots, focus, aspect, reduced, invalidate]);
  return (
    <CameraControls
      ref={controls} minDistance={4} maxDistance={240} maxPolarAngle={Math.PI / 2 - 0.05} smoothTime={0.45} draggingSmoothTime={0.1}
      boundaryEnclosesCamera={false}
    />
  );
}

/** The name board over a car: place, code and places gained or lost. Drawn once, not laid out by the page. */
class Tag {
  readonly sprite: Sprite;
  private readonly canvas = document.createElement("canvas");
  private readonly texture: CanvasTexture;
  private place = "";
  private change: number | null = null;

  constructor(private readonly code: string, private readonly color: string) {
    this.canvas.width = 384;
    this.canvas.height = 120;
    this.texture = new CanvasTexture(this.canvas);
    this.texture.colorSpace = SRGBColorSpace;
    this.texture.minFilter = LinearFilter;
    this.sprite = new Sprite(new SpriteMaterial({ map: this.texture, transparent: true, depthWrite: false, toneMapped: false, fog: true }));
  }

  show(place: string, change: number | null): void {
    if (place === this.place && change === this.change) return;
    this.place = place;
    this.change = change;
    this.redraw();
  }

  redraw(): void {
    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    const face = getComputedStyle(document.documentElement).getPropertyValue("--font-saira-condensed").trim();
    const font = (px: number, weight = 700) => `${weight} ${px}px ${face ? `${face}, ` : ""}"Arial Narrow", sans-serif`;
    ctx.clearRect(0, 0, 384, 120);
    const moved = this.change !== null && this.change !== 0;
    const width = moved ? 384 : 290;
    const x = (384 - width) / 2;
    ctx.fillStyle = "#0b0c0f";
    ctx.beginPath();
    ctx.roundRect(x, 10, width, 100, 14);
    ctx.fill();
    ctx.fillStyle = this.color;
    ctx.beginPath();
    ctx.roundRect(x + 10, 22, 10, 76, 4);
    ctx.fill();
    ctx.textBaseline = "alphabetic";
    ctx.textAlign = "left";
    ctx.fillStyle = "#f4f5f7";
    ctx.font = font(74);
    ctx.fillText(this.place, x + 32, 86);
    ctx.font = font(74, 800);
    ctx.textAlign = "right";
    ctx.fillText(this.code, x + 276, 86);
    if (moved) {
      const up = this.change! > 0;
      ctx.fillStyle = up ? "#2ee58b" : "#ff6b6b";
      ctx.beginPath();
      const [tx, ty] = [x + 304, 60];
      ctx.moveTo(tx, ty + (up ? -16 : 16));
      ctx.lineTo(tx - 14, ty + (up ? 12 : -12));
      ctx.lineTo(tx + 14, ty + (up ? 12 : -12));
      ctx.fill();
      ctx.font = font(52);
      ctx.fillText(String(Math.abs(this.change!)), x + 374, 78);
    }
    this.texture.needsUpdate = true;
  }

  dispose(): void {
    this.texture.dispose();
    this.sprite.material.dispose();
  }
}
