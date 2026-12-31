"use client";

import { useThree } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef } from "react";
import { BackSide, BufferAttribute, BufferGeometry, CanvasTexture, Color, DoubleSide, type InstancedMesh, type Material, Object3D, SRGBColorSpace } from "three";
import { skyEnvironment } from "../scene/environment";
import { useQuality } from "../scene/use-quality";
import { barrierMesh, cityBlocks, deckMesh, fenceMesh, groundMesh, HALF_ROAD_M, kerbMesh, layOut, roadMesh, vergeMesh, type Block, type MeshData } from "./circuit-geometry";
import type { CircuitLine } from "./circuit-line";
import { createCircuitMaterials } from "./circuit-materials";

/** Paint for the strips along the road's edges: rgb 0 to 1 and strength, by distance. Left is lap A's. */
export type StripPaint = (s: number, side: "left" | "right") => readonly [number, number, number, number];

export const HAZE = "#a9b6c4";

function geometry(data: MeshData): BufferGeometry {
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(data.position, 3));
  g.setAttribute("uv", new BufferAttribute(data.uv, 2));
  g.setIndex(new BufferAttribute(data.index, 1));
  g.computeVertexNormals();
  return g;
}

export function CircuitScene({ line, paint, boards = true }: { line: CircuitLine; paint?: StripPaint | undefined; boards?: boolean }) {
  const { circuitStep_m } = useQuality();
  const invalidate = useThree((s) => s.invalidate);
  const parts = useMemo(() => {
    const layout = layOut(line, circuitStep_m);
    const ground = groundMesh(layout);
    return {
      road: geometry(roadMesh(layout)),
      verges: ([1, -1] as const).map((side) => geometry(vergeMesh(layout, side))),
      kerbs: ([1, -1] as const).map((side) => geometry(kerbMesh(layout, side))),
      barriers: ([1, -1] as const).map((side) => geometry(barrierMesh(layout, side))),
      fences: layout.kind === "permanent" ? [] : ([1, -1] as const).map((side) => geometry(fenceMesh(layout, side))),
      blocks: line.source.setting?.surroundings === "urban" && layout.kind !== "permanent" ? cityBlocks(layout) : [],
      deck: geometry(deckMesh(layout)),
      ground: geometry(ground.mesh),
      centre: ground.centre,
      radius: ground.radius,
    };
  }, [line, circuitStep_m]);
  const materials = useMemo(() => createCircuitMaterials(line.length, line.source.sectors_m, line.source.setting), [line]);

  useEffect(() => () => {
    for (const g of [parts.road, parts.deck, parts.ground, ...parts.verges, ...parts.kerbs, ...parts.barriers, ...parts.fences]) g.dispose();
  }, [parts]);
  useEffect(() => () => materials.dispose(), [materials]);

  useEffect(() => {
    const uv = parts.road.getAttribute("uv");
    for (const [name, side] of [["aLeft", "left"], ["aRight", "right"]] as const) {
      const values = new Float32Array(uv.count * 4);
      if (paint) for (let i = 0; i < uv.count; i++) values.set(paint(uv.getY(i), side), i * 4);
      parts.road.setAttribute(name, new BufferAttribute(values, 4));
    }
    invalidate();
  }, [parts, paint, invalidate]);

  return (
    <>
      <mesh geometry={parts.road} material={materials.road} receiveShadow />
      {parts.verges.map((g, i) => <mesh key={i} geometry={g} material={materials.verge} receiveShadow />)}
      {parts.kerbs.map((g, i) => <mesh key={i} geometry={g} material={materials.kerb} receiveShadow />)}
      {parts.barriers.map((g, i) => <mesh key={i} geometry={g} material={materials.barrier} />)}
      {parts.fences.map((g, i) => <mesh key={i} geometry={g} material={materials.fence} />)}
      {parts.blocks.length > 0 ? <Blocks key={parts.blocks.length} blocks={parts.blocks} material={materials.building} /> : null}
      <mesh geometry={parts.deck} material={materials.concrete} />
      <mesh geometry={parts.ground} material={materials.ground} />
      <mesh position={[parts.centre.x, parts.centre.y - 14, parts.centre.z]} rotation-x={-Math.PI / 2} material={materials.ground}>
        <circleGeometry args={[parts.radius + 5000, 48]} />
      </mesh>
      <Gantry line={line} />
      {boards ? <Boards line={line} /> : null}
      <Sky />
    </>
  );
}

const SHADES = ["#8d8f90", "#a39c91", "#777d84", "#b0aca3"].map((c) => new Color(c));

function Blocks({ blocks, material }: { blocks: Block[]; material: Material }) {
  const mesh = useRef<InstancedMesh>(null);
  useLayoutEffect(() => {
    const m = mesh.current;
    if (!m) return;
    const o = new Object3D();
    blocks.forEach((b, i) => {
      o.position.set(b.x, b.y + b.height / 2, b.z);
      o.rotation.y = b.heading;
      o.scale.set(b.width, b.height, b.depth);
      o.updateMatrix();
      m.setMatrixAt(i, o.matrix);
      m.setColorAt(i, SHADES[i % SHADES.length]!);
    });
    m.instanceMatrix.needsUpdate = true;
    if (m.instanceColor) m.instanceColor.needsUpdate = true;
    m.computeBoundingSphere();
    return () => void m.dispose();
  }, [blocks]);
  return (
    <instancedMesh ref={mesh} args={[undefined, material, blocks.length]}>
      <boxGeometry />
    </instancedMesh>
  );
}

/** Marks the timing line. Every circuit has something here; this one is generic. */
function Gantry({ line }: { line: CircuitLine }) {
  const p = useMemo(() => line.poseAt(0), [line]);
  const span = HALF_ROAD_M + 1.4;
  return (
    <group position={[p.x, p.y, p.z]} rotation-y={p.heading}>
      {[1, -1].map((side) => (
        <mesh key={side} position={[0, 2.9, side * span]}>
          <boxGeometry args={[0.35, 6.6, 0.35]} />
          <meshStandardMaterial color="#22252a" roughness={0.6} />
        </mesh>
      ))}
      <mesh position={[0, 6.1, 0]}>
        <boxGeometry args={[0.6, 0.9, span * 2 + 0.4]} />
        <meshStandardMaterial color="#1a1c20" roughness={0.6} />
      </mesh>
      <mesh position={[-0.31, 6.1, 0]} rotation-y={-Math.PI / 2}>
        <planeGeometry args={[7, 0.72]} />
        <meshBasicMaterial map={plate("START / FINISH", 7 / 0.72)} toneMapped={false} />
      </mesh>
    </group>
  );
}

const plates = new Map<string, CanvasTexture>();
/** Text on a sign. Kept for the life of the page: there are only a few dozen small ones. */
function plate(text: string, aspect: number, back = "#101215", ink = "#f5f5f7"): CanvasTexture {
  const key = `${text}|${aspect}|${back}`;
  const known = plates.get(key);
  if (known) return known;
  const canvas = document.createElement("canvas");
  canvas.height = 128;
  canvas.width = Math.round(128 * aspect);
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = back;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = ink;
    ctx.font = `700 ${aspect < 1.2 ? 92 : 76}px "Barlow Condensed", "Arial Narrow", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, canvas.width / 2, 70, canvas.width - 12);
  }
  const t = new CanvasTexture(canvas);
  t.colorSpace = SRGBColorSpace;
  t.anisotropy = 8;
  plates.set(key, t);
  return t;
}

/** Signs beside the road: turn numbers (the circuit's own when they are known, otherwise our count of the corners) and the distance every 500 m. */
function Boards({ line }: { line: CircuitLine }) {
  const signs = useMemo(() => {
    const at = (s: number, side: 1 | -1) => {
      const road = line.poseAt(s);
      const p = line.poseAt(s, side * (HALF_ROAD_M + 1.9));
      return { position: [p.x, p.y - 0.1, p.z] as const, heading: road.heading };
    };
    const { corners: found, turns } = line.source;
    const places = turns.length > 0
      ? turns.map((t) => ({ text: t.number, s: t.at_m - 30, left: line.curvatureAt(t.at_m) > 0 })).filter((t, i, all) => t.text !== all[i - 1]?.text)
      : found.map((c) => ({ text: c.number, s: c.start_m, left: c.direction === "left" }));
    const corners = places.map((c) => ({ ...at(c.s, c.left ? -1 : 1), key: `c${c.text}`, text: String(c.text), width: 0.8, back: "#f2f2ef", ink: "#101215" }));
    const distances = Array.from({ length: Math.floor((line.length - 200) / 500) }, (_, i) => ({
      ...at((i + 1) * 500, 1), key: `d${i}`, text: `${((i + 1) / 2).toFixed(1)} km`, width: 1.7, back: "#101215", ink: "#f5f5f7",
    }));
    return [...corners, ...distances];
  }, [line]);
  return signs.map((b) => (
    <group key={b.key} position={b.position} rotation-y={b.heading}>
      <mesh position={[0.04, 0.55, 0]}>
        <boxGeometry args={[0.06, 1.3, 0.06]} />
        <meshStandardMaterial color="#2a2d32" />
      </mesh>
      <mesh position={[0, 1.45, 0]} rotation-y={-Math.PI / 2}>
        <planeGeometry args={[b.width, 0.8]} />
        <meshStandardMaterial map={plate(b.text, b.width / 0.8, b.back, b.ink)} roughness={0.7} side={DoubleSide} />
      </mesh>
    </group>
  ));
}

function Sky() {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const invalidate = useThree((s) => s.invalidate);
  const colours = useMemo(() => ({ haze: { value: new Color(HAZE) }, high: { value: new Color("#4f7098") } }), []);
  useEffect(() => {
    const target = skyEnvironment(gl);
    scene.environment = target.texture;
    scene.environmentIntensity = 0.75;
    invalidate();
    return () => {
      scene.environment = null;
      target.dispose();
    };
  }, [gl, scene, invalidate]);
  return (
    <>
      <fog attach="fog" args={[HAZE, 260, 2600]} />
      {/* Drawn at the far plane whatever its size, so it never needs to move with the camera. */}
      <mesh renderOrder={-10} frustumCulled={false}>
        <sphereGeometry args={[1, 24, 16]} />
        <shaderMaterial
          side={BackSide}
          depthWrite={false}
          uniforms={colours}
          vertexShader="varying vec3 d; void main() { d = position; vec4 p = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.0); gl_Position = p.xyww; }"
          fragmentShader="varying vec3 d; uniform vec3 haze; uniform vec3 high; void main() { gl_FragColor = vec4(mix(haze, high, smoothstep(0.0, 0.55, normalize(d).y)), 1.0); 
          #include <colorspace_fragment>
          }"
        />
      </mesh>
    </>
  );
}
