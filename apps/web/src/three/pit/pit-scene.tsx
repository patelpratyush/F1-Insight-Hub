"use client";

import { CameraControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CylinderGeometry, Group, Mesh, MeshStandardMaterial } from "three";
import { ContactShadow } from "../car/contact-shadow";
import type { CarInstance } from "../car/car-instance";
import { F1Car } from "../car/f1-car";
import { SceneCanvas } from "../scene/scene-canvas";
import { Studio } from "../scene/studio";
import { useQuality } from "../scene/use-quality";
import { restingState, type Compound, type Livery } from "../types";
import { pitPose, STOP_S, type PitPose } from "./pit-stop";

export interface PitSceneProps {
  livery: Livery;
  /** The tyres on the car now, or before the stop being shown. */
  compound: Compound;
  /** Set to play a stop; a new `id` plays it again. */
  stop: { id: number; to: Compound; speed: number } | null;
  onPhase?: (phase: PitPose["phase"] | null) => void;
  label: string;
  className?: string;
}

export function PitScene({ label, className, ...scene }: PitSceneProps) {
  return (
    <SceneCanvas label={label} className={className ?? ""} animate={scene.stop !== null} camera={{ position: [5.4, 2.5, 6.6], fov: 32 }} loadingLabel="Rolling the car out"
      fallback={<p className="text-carbon-200">The timeline and its table don&apos;t need it.</p>}
    >
      <World {...scene} />
    </SceneCanvas>
  );
}

const CORNERS = ["fl", "fr", "rl", "rr"] as const;
/** Where a set of wheels waits, out from the car and along it. */
const OUT_M = 0.85;
const ALONG_M = 0.95;

function World({ livery, compound, stop, onPhase }: Omit<PitSceneProps, "label" | "className">) {
  const { detail } = useQuality();
  const invalidate = useThree((s) => s.invalidate);
  const [car, setCar] = useState<CarInstance | null>(null);
  const [spare, setSpare] = useState<CarInstance | null>(null);
  const gotCar = useCallback((c: CarInstance) => setCar(c), []);
  const gotSpare = useCallback((c: CarInstance) => {
    c.setLooks((p) => (p.startsWith("wheel_") ? "normal" : "hidden"));
    setSpare(c);
  }, []);
  const holder = useRef<Group>(null);
  const state = useRef(restingState());
  const clock = useRef(0);
  const phase = useRef<PitPose["phase"] | null>(null);
  const tools = useMemo(() => new PitTools(livery.accent), [livery.accent]);
  useEffect(() => () => tools.dispose(), [tools]);
  useEffect(() => {
    clock.current = 0;
    phase.current = null;
    invalidate();
  }, [stop, invalidate]);
  useEffect(() => invalidate(), [compound, car, spare, invalidate]);

  useFrame((_, dt) => {
    if (!car || !spare || !holder.current) return;
    if (stop) clock.current = Math.min(STOP_S, clock.current + Math.min(dt, 0.05) * stop.speed);
    const done = !stop || clock.current >= STOP_S;
    const pose = stop && !done ? pitPose(clock.current) : null;
    const now = pose?.phase ?? null;
    if (now !== phase.current) {
      phase.current = now;
      onPhase?.(now);
    }
    const fitted = pose?.fitted ?? "old";
    car.setCompound(stop && (done || fitted === "new") ? stop.to : compound);
    spare.setCompound(stop?.to ?? compound);
    holder.current.position.x = pose?.x ?? 0;
    car.root.position.y = pose?.lift ?? 0;
    state.current.rolled_m = pose?.rolled ?? 0;
    car.apply(state.current);
    for (const corner of CORNERS) {
      const side = corner[1] === "l" ? -1 : 1;
      const away = pose && pose.fitted === "none" ? pose.oldWheel : 0;
      place(car, corner, away, side, -1, pose?.lift ?? 0);
      place(spare, corner, pose?.newWheel ?? 0, side, 1, pose?.lift ?? 0);
    }
    // The new set waits beside the box until it is on the car.
    spare.root.visible = pose !== null && fitted !== "new";
    tools.apply(pose);
  });

  return (
    <>
      <Studio extent={5} />
      <group ref={holder}>
        <F1Car livery={livery} number={null} code={null} compound={compound} detail={detail} onReady={gotCar} contactShadow={false} />
        <ContactShadow />
      </group>
      <F1Car livery={livery} number={null} code={null} compound={compound} detail={detail} onReady={gotSpare} contactShadow={false} />
      <primitive object={tools.root} />
      <Box color={livery.primary} />
      <CameraControls minDistance={3} maxDistance={16} maxPolarAngle={Math.PI / 2 - 0.05} smoothTime={0.3} draggingSmoothTime={0.1} />
    </>
  );
}

/** Slides a wheel off its hub, then along the car and down onto the ground. `away` 0 is fitted. */
function place(car: CarInstance, corner: (typeof CORNERS)[number], away: number, side: number, along: number, lift: number) {
  const wheel = car.parts.get(`wheel_${corner}`);
  const home = car.pivot(`wheel_${corner}`);
  if (!wheel || !home) return;
  const off = Math.min(1, away / 0.55);
  const walk = Math.max(0, (away - 0.35) / 0.65);
  const own = car.root.position.y;
  wheel.position.set(home.x + along * walk * ALONG_M, home.y - own + lift * (1 - off), home.z + side * off * OUT_M);
}

/** Two jacks and four wheel guns. Props, not people: a real stop needs about twenty. */
class PitTools {
  readonly root = new Group();
  private readonly guns: { mesh: Group; side: number }[] = [];
  private readonly jacks: { mesh: Group; end: number }[] = [];
  private readonly metal = new MeshStandardMaterial({ color: "#aeb4bb", metalness: 0.9, roughness: 0.35 });
  private readonly dark = new MeshStandardMaterial({ color: "#1d2024", roughness: 0.7 });
  private readonly paint: MeshStandardMaterial;
  private readonly rod = new CylinderGeometry(1, 1, 1, 20);

  constructor(color: string) {
    this.paint = new MeshStandardMaterial({ color, roughness: 0.4 });
    const bar = (group: Group, material: MeshStandardMaterial, r: number, length: number, at: [number, number, number], turn: [number, number, number]) => {
      const m = new Mesh(this.rod, material);
      m.scale.set(r, length, r);
      m.position.set(...at);
      m.rotation.set(...turn);
      m.castShadow = true;
      group.add(m);
    };
    for (const [x, side] of [[1.315, -1], [1.315, 1], [-2.287, -1], [-2.287, 1]] as const) {
      const g = new Group();
      bar(g, this.metal, 0.035, 0.12, [0, 0, side * 0.06], [Math.PI / 2, 0, 0]); // socket
      bar(g, this.paint, 0.055, 0.24, [0, 0, side * 0.23], [Math.PI / 2, 0, 0]); // body
      bar(g, this.dark, 0.024, 0.18, [0, -0.11, side * 0.29], [0, 0, 0]); // grip
      g.position.set(x, 0.36, 0);
      this.guns.push({ mesh: g, side });
      this.root.add(g);
    }
    for (const end of [1, -1]) {
      const g = new Group();
      bar(g, this.metal, 0.03, 0.62, [0, 0.09, 0], [Math.PI / 2, 0, 0]);
      for (const z of [-0.27, 0.27]) {
        bar(g, this.dark, 0.075, 0.05, [end * 0.16, 0.075, z], [Math.PI / 2, 0, 0]);
        bar(g, this.paint, 0.02, 0.42, [end * 0.02, 0.1, z], [0, 0, Math.PI / 2]);
      }
      bar(g, this.paint, 0.022, 1.25, [end * 0.62, 0.44, 0], [0, 0, end * -0.98]);
      bar(g, this.dark, 0.026, 0.5, [end * 1.13, 0.79, 0], [Math.PI / 2, 0, 0]);
      this.jacks.push({ mesh: g, end });
      this.root.add(g);
    }
  }

  apply(pose: PitPose | null): void {
    this.root.visible = pose !== null;
    if (!pose) return;
    const standing = pose.x === 0;
    for (const { mesh, side } of this.guns) mesh.position.z = side * (1.0 + (1 - pose.guns) * 1.25);
    for (const { mesh, end } of this.jacks) {
      // Clear of the car's path until it stops; the front jack steps aside before it goes.
      mesh.visible = standing;
      mesh.position.set(end * 2.8, pose.lift, 0);
    }
  }

  dispose(): void {
    this.rod.dispose();
    this.metal.dispose();
    this.dark.dispose();
    this.paint.dispose();
  }
}

/** The painted box and a marker for each front wheel. */
function Box({ color }: { color: string }) {
  const line = (key: string, at: [number, number], size: [number, number], tint = "#c9ced6") => (
    <mesh key={key} rotation-x={-Math.PI / 2} position={[at[0], 0.003, at[1]]} renderOrder={-2}>
      <planeGeometry args={size} />
      <meshBasicMaterial color={tint} transparent opacity={0.75} depthWrite={false} />
    </mesh>
  );
  return (
    <>
      {[-1, 1].map((z) => line(`side${z}`, [-0.3, z * 1.75], [7.4, 0.1]))}
      {line("front", [3.4, 0], [0.1, 3.6])}
      {[-1, 1].map((z) => line(`mark${z}`, [1.75, z * 0.84], [0.12, 0.62], color))}
    </>
  );
}
