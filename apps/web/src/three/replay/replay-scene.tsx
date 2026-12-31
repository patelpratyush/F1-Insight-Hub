"use client";

import { OrbitControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, type ComponentRef } from "react";
import { DirectionalLight, Object3D, PerspectiveCamera, Vector3, type Group } from "three";
import type { ReplayClock } from "@/lib/replay-clock";
import type { CameraMode } from "../cameras/modes";
import { CameraRig } from "../cameras/rig";
import { F1Car } from "../car/f1-car";
import { CircuitScene, type StripPaint } from "../circuit/circuit-scene";
import { SceneCanvas } from "../scene/scene-canvas";
import { useQuality } from "../scene/use-quality";
import type { Livery } from "../types";
import type { CarId, ReplayEngine, Runner, Spacing } from "./engine";
import type { SyncMode } from "./lap-data";

export interface CarLook {
  livery: Livery;
  number: number | null;
  code: string;
}
export type Visibility = "solid" | "ghost" | "hidden";

export interface ReplaySceneProps {
  engine: ReplayEngine;
  clock: ReplayClock;
  playing: boolean;
  looks: { a: CarLook; b: CarLook | null };
  show: Record<CarId, Visibility>;
  sync: SyncMode;
  spacing: Spacing;
  camera: CameraMode;
  /** The car the camera follows. */
  focus: CarId;
  /** Two pictures, one per car, each with its own camera. */
  split: boolean;
  paint?: StripPaint | undefined;
  reduced: boolean;
  /** Changing this puts the free camera back beside the car. */
  resetKey: number;
}

export function ReplayScene({ label, className, ...world }: ReplaySceneProps & { label: string; className?: string }) {
  return (
    <SceneCanvas
      label={label} animate={world.playing} className={className ?? ""} loadingLabel="Loading the circuit and cars"
      camera={{ position: [0, 40, 60], fov: 50, near: 0.25, far: 7000 }}
    >
      <World {...world} />
    </SceneCanvas>
  );
}

const SUN = new Vector3(0.45, 0.75, 0.4).multiplyScalar(40);
const subjectOf = (r: Runner) => ({ progress_m: r.reading.progress_m, left: r.left, pose: r.pose, speed_kph: r.reading.speed_kph });

function World({ engine, clock, playing, looks, show, sync, spacing, camera: mode, focus, split, paint, reduced, resetKey }: ReplaySceneProps) {
  const { shadowMap } = useQuality();
  const camera = useThree((s) => s.camera) as PerspectiveCamera;
  const invalidate = useThree((s) => s.invalidate);
  const second = useMemo(() => new PerspectiveCamera(50, 1, 0.25, 7000), []);
  const rigs = useMemo(() => [new CameraRig(engine.line), new CameraRig(engine.line)] as const, [engine]);
  const carA = useRef<Group>(null);
  const carB = useRef<Group>(null);
  const orbit = useRef<ComponentRef<typeof OrbitControls>>(null);
  const followed = useRef(new Vector3());
  const sun = useMemo(() => {
    const light = new DirectionalLight("#fff4e4", 3.1);
    light.target = new Object3D();
    return light;
  }, []);
  const both = split && engine.b !== null;
  const followedCar = focus === "b" && engine.b ? engine.b : engine.a;

  useEffect(() => clock.subscribeFrame(() => invalidate()), [clock, invalidate]);
  useEffect(() => invalidate(), [show, sync, spacing, mode, focus, both, invalidate]);
  useEffect(() => {
    sun.castShadow = shadowMap > 0;
    sun.shadow.mapSize.set(shadowMap || 512, shadowMap || 512);
    sun.shadow.normalBias = 0.03;
    sun.shadow.bias = -0.0004;
    Object.assign(sun.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8, near: 5, far: 75 });
    sun.shadow.camera.updateProjectionMatrix();
    sun.shadow.map?.dispose();
    sun.shadow.map = null;
    invalidate();
    return () => sun.dispose();
  }, [sun, shadowMap, invalidate]);

  // The free camera starts from a view beside the car, then the pointer takes over.
  useEffect(() => {
    if (mode !== "free") return;
    const { x, y, z, heading } = followedCar.pose;
    followed.current.set(x, y, z);
    camera.position.set(x - Math.cos(heading) * 9 - Math.sin(heading) * 6, y + 3.6, z + Math.sin(heading) * 9 - Math.cos(heading) * 6);
    camera.fov = 48;
    camera.updateProjectionMatrix();
    orbit.current?.target.set(x, y + 0.5, z);
    orbit.current?.update();
    invalidate();
  }, [mode, resetKey, followedCar, camera, invalidate]);

  // First in the frame: put both cars where the clock says, before anything looks at them.
  useFrame(() => {
    engine.update(clock.t / 1000, sync, spacing);
    for (const [ref, r] of [[carA, engine.a], [carB, engine.b]] as const) {
      const group = ref.current;
      if (!group || !r) continue;
      group.position.set(r.pose.x, r.pose.y, r.pose.z);
      group.rotation.set(0, r.pose.heading, r.pose.slope, "YZX");
    }
  }, -3);

  const lightUp = (r: Runner) => {
    sun.target.position.set(r.pose.x, r.pose.y, r.pose.z);
    sun.position.copy(sun.target.position).add(SUN);
    sun.target.updateMatrixWorld();
  };

  useFrame((_, dt) => {
    const seconds = clock.t / 1000;
    const main = both ? engine.a : followedCar;
    if (mode === "free" && !both) {
      const { x, y, z } = main.pose;
      const [dx, dy, dz] = [x - followed.current.x, y - followed.current.y, z - followed.current.z];
      followed.current.set(x, y, z);
      camera.position.set(camera.position.x + dx, Math.max(camera.position.y + dy, y + 0.3), camera.position.z + dz);
      orbit.current?.target.set(orbit.current.target.x + dx, orbit.current.target.y + dy, orbit.current.target.z + dz);
      orbit.current?.update();
    }
    const view = both && mode === "free" ? "chase" : mode;
    let easing = rigs[0].aim(camera, view, subjectOf(main), seconds, dt, reduced);
    if (both && engine.b) easing = rigs[1].aim(second, view, subjectOf(engine.b), seconds, dt, reduced) || easing;
    lightUp(main);
    if (easing && !playing) invalidate();
  }, -2);

  return (
    <>
      <CircuitScene line={engine.line} paint={paint} />
      <primitive object={sun} />
      <primitive object={sun.target} />
      <group ref={carA}>
        <ReplayCar runner={engine.a} look={looks.a} show={show.a} main={focus === "a" || both} />
      </group>
      {engine.b && looks.b ? (
        <group ref={carB}>
          <ReplayCar runner={engine.b} look={looks.b} show={show.b} main={focus === "b" || both} />
        </group>
      ) : null}
      {mode === "free" && !both ? <OrbitControls ref={orbit} enablePan={false} minDistance={2.6} maxDistance={420} maxPolarAngle={Math.PI / 2 - 0.04} enableDamping={false} /> : null}
      {both && engine.b ? <SplitView second={second} first={engine.a} other={engine.b} light={lightUp} /> : null}
    </>
  );
}

function ReplayCar({ runner, look, show, main }: { runner: Runner; look: CarLook; show: Visibility; main: boolean }) {
  const { detail, otherDetail } = useQuality();
  const state = useRef(runner.state);
  useEffect(() => {
    state.current = runner.state;
  }, [runner]);
  if (show === "hidden") return null;
  return (
    <F1Car
      livery={look.livery} number={look.number} code={look.code} compound={runner.lap.compound} state={state}
      detail={main ? detail : otherDetail} opacity={show === "ghost" ? 0.38 : 1} display={main}
    />
  );
}

/** Draws the frame twice, side by side or one above the other when the panel is tall. */
function SplitView({ second, first, other, light }: { second: PerspectiveCamera; first: Runner; other: Runner; light: (r: Runner) => void }) {
  const { gl, scene, camera, size } = useThree();
  useEffect(() => {
    const cam = camera as PerspectiveCamera;
    return () => {
      gl.setScissorTest(false);
      gl.setViewport(0, 0, size.width, size.height);
      cam.aspect = size.width / size.height;
      cam.updateProjectionMatrix();
    };
  }, [gl, camera, size]);
  useFrame(() => {
    const tall = size.width < size.height;
    const [w, h] = tall ? [size.width, size.height / 2] : [size.width / 2, size.height];
    gl.setScissorTest(true);
    for (const [cam, r, x, y] of [[camera as PerspectiveCamera, first, 0, tall ? h : 0], [second, other, tall ? 0 : w, 0]] as const) {
      if (Math.abs(cam.aspect - w / h) > 1e-4) {
        cam.aspect = w / h;
        cam.updateProjectionMatrix();
      }
      cam.updateMatrixWorld();
      light(r);
      gl.setViewport(x, y, w, h);
      gl.setScissor(x, y, w, h);
      gl.render(scene, cam);
    }
    gl.setScissorTest(false);
  }, 1);
  return null;
}
