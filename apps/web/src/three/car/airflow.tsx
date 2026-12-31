"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import { AdditiveBlending, CatmullRomCurve3, Color, ShaderMaterial, TubeGeometry, Vector3 } from "three";

type P = [number, number, number];
const mirror = (path: P[]): P[] => path.map(([x, y, z]) => [x, y, -z]);

/**
 * Hand-drawn paths that show the idea of the flow: over the wings, round the cockpit, under the floor and
 * out through the diffuser. They are an illustration. Nothing here is computed, and the page says so.
 */
const HALF: { path: P[]; under?: true }[] = [
  { path: [[4.2, 0.3, 0.7], [2.9, 0.3, 0.7], [2.45, 0.32, 0.7], [2.05, 0.5, 0.72], [1.6, 0.86, 0.74], [0.6, 0.95, 0.86], [-1, 0.85, 0.95], [-3, 0.95, 1.0], [-5, 1.0, 1.0]] },
  { path: [[4.2, 0.22, 0.95], [2.8, 0.22, 0.98], [2.2, 0.26, 1.08], [1.4, 0.32, 1.22], [0.2, 0.34, 1.16], [-1.4, 0.32, 1.14], [-2.6, 0.34, 1.24], [-5, 0.4, 1.3]] },
  { path: [[4.2, 0.42, 0.12], [2.7, 0.4, 0.12], [2.0, 0.56, 0.16], [1.0, 0.75, 0.24], [0.5, 0.82, 0.4], [-0.2, 0.86, 0.45], [-1.2, 0.74, 0.42], [-2.2, 0.62, 0.3], [-2.9, 0.75, 0.3], [-5, 1.1, 0.3]] },
  { path: [[4.2, 0.6, 0.05], [2.6, 0.52, 0.05], [1.5, 0.76, 0.05], [0.75, 0.98, 0.06], [0.1, 1.09, 0.1], [-0.4, 1.16, 0.14], [-1.4, 1.06, 0.12], [-2.2, 1.06, 0.12], [-2.75, 1.16, 0.12], [-3.2, 1.36, 0.12], [-5, 1.7, 0.12]] },
  { path: [[4.2, 0.9, 0.42], [1.5, 0.95, 0.42], [0, 1.06, 0.42], [-1.6, 1.0, 0.42], [-2.35, 0.98, 0.42], [-2.75, 1.1, 0.42], [-3.2, 1.34, 0.42], [-5, 1.72, 0.42]] },
  { path: [[4.2, 0.36, 0.32], [2.2, 0.34, 0.34], [1.3, 0.3, 0.4], [0.5, 0.3, 0.62], [-0.2, 0.28, 0.76], [-1.0, 0.27, 0.66], [-1.8, 0.34, 0.4], [-2.6, 0.46, 0.32], [-5, 0.75, 0.32]] },
  { path: [[4.2, 0.12, 0.35], [1.6, 0.1, 0.35], [0.4, 0.05, 0.38], [-0.6, 0.035, 0.42], [-1.6, 0.06, 0.42], [-2.3, 0.18, 0.42], [-3.0, 0.42, 0.42], [-5, 0.85, 0.42]], under: true },
  { path: [[4.2, 0.12, 0.15], [1.6, 0.1, 0.18], [0.4, 0.06, 0.22], [-0.6, 0.035, 0.22], [-1.6, 0.06, 0.2], [-2.3, 0.18, 0.18], [-3.0, 0.44, 0.18], [-5, 0.9, 0.18]], under: true },
];

export function Airflow({ moving = true }: { moving?: boolean }) {
  const material = useMemo(
    () =>
      new ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: AdditiveBlending,
        uniforms: { uTime: { value: 0 }, uColor: { value: new Color("#bfe0ff") } },
        vertexShader: "varying float along; void main() { along = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: /* glsl */ `
          uniform float uTime; uniform vec3 uColor; varying float along;
          void main() {
            float ends = smoothstep(0.0, 0.12, along) * (1.0 - smoothstep(0.8, 1.0, along));
            float dash = smoothstep(0.0, 0.5, fract(along * 5.0 - uTime));
            gl_FragColor = vec4(uColor, ends * mix(0.16, 0.7, dash));
          }`,
      }),
    [],
  );
  const under = useMemo(() => {
    const m = material.clone();
    m.uniforms.uColor!.value = new Color("#ffd27a");
    return m;
  }, [material]);
  const tubes = useMemo(
    () =>
      HALF.flatMap(({ path, under: low }) =>
        [path, mirror(path)].map((p) => ({ low, geometry: new TubeGeometry(new CatmullRomCurve3(p.map((v) => new Vector3(...v)), false, "centripetal"), 110, 0.0065, 6) })),
      ),
    [],
  );
  useEffect(
    () => () => {
      for (const t of tubes) t.geometry.dispose();
      material.dispose();
      under.dispose();
    },
    [tubes, material, under],
  );
  useFrame((_, dt) => {
    if (!moving) return;
    for (const m of [material, under]) m.uniforms.uTime!.value = ((m.uniforms.uTime!.value as number) + Math.min(dt, 0.05) * 0.9) % 1;
  });
  return tubes.map((t, i) => <mesh key={i} geometry={t.geometry} material={t.low ? under : material} />);
}
