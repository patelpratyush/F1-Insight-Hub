"use client";

import { MeshReflectorMaterial } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { useEffect } from "react";
import { Color } from "three";
import { studioEnvironment, type StudioTone } from "./environment";
import { useQuality } from "./use-quality";

const FLOOR: Record<StudioTone, string> = { dark: "#17191d", light: "#b9bdc4" };
const WALL: Record<StudioTone, string> = { dark: "#101216", light: "#c9ccd2" };

/** Reflection map, key and rim lights, and a floor that fades into the backdrop. */
export function Studio({ tone = "dark", floor = true, extent = 3.6 }: { tone?: StudioTone; floor?: boolean; extent?: number }) {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const invalidate = useThree((s) => s.invalidate);
  const { shadowMap, reflections } = useQuality();
  useEffect(() => {
    const target = studioEnvironment(gl, tone);
    scene.environment = target.texture;
    scene.environmentIntensity = tone === "dark" ? 0.66 : 0.8;
    scene.background = new Color(WALL[tone]);
    invalidate();
    return () => {
      scene.environment = null;
      scene.background = null;
      target.dispose();
    };
  }, [gl, scene, tone, invalidate]);
  return (
    <>
      <fog attach="fog" args={[WALL[tone], 9, 24]} />
      <directionalLight
        key={shadowMap}
        color="#fffaf2" intensity={1.35} position={[3.5, 7, 4.5]} castShadow={shadowMap > 0}
        shadow-mapSize={[shadowMap || 512, shadowMap || 512]} shadow-normalBias={0.018} shadow-bias={-0.0004} shadow-radius={5}
        shadow-camera-left={-extent} shadow-camera-right={extent} shadow-camera-top={extent} shadow-camera-bottom={-extent}
        shadow-camera-near={2} shadow-camera-far={15}
      />
      <directionalLight color="#e8f4ff" intensity={1.5} position={[-4, 3.5, -6]} />
      {floor ? (
        <mesh rotation-x={-Math.PI / 2} receiveShadow>
          <circleGeometry args={[26, 64]} />
          {reflections ? (
            <MeshReflectorMaterial
              color={FLOOR[tone]} resolution={1024} mixBlur={1} mixStrength={tone === "dark" ? 6 : 1.2} blur={[260, 90]} roughness={0.72} metalness={0.1}
              depthScale={0.9} minDepthThreshold={0.2} maxDepthThreshold={1.3} mirror={0.35}
            />
          ) : (
            <meshStandardMaterial color={FLOOR[tone]} roughness={0.55} metalness={0.1} />
          )}
        </mesh>
      ) : null}
    </>
  );
}
