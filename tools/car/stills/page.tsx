"use client";
// Development only: draws one car on a transparent page for stills.cjs. See tools/car/README.md.
import { useThree } from "@react-three/fiber";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { liveryFor } from "@/three/car/livery";
import { F1Car } from "@/three/car/f1-car";
import { studioEnvironment } from "@/three/scene/environment";
import { SceneCanvas } from "@/three/scene/scene-canvas";

function Light() {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const camera = useThree((s) => s.camera);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    scene.environment = studioEnvironment(gl, "dark").texture;
    scene.environmentIntensity = 0.62;
    camera.lookAt(-0.35, 0.42, 0);
    invalidate();
  }, [gl, scene, camera, invalidate]);
  return (
    <>
      <directionalLight color="#fffaf2" intensity={1.2} position={[3.5, 7, 4.5]} />
      <directionalLight color="#e8f4ff" intensity={1.8} position={[-4, 3.5, -6]} />
    </>
  );
}

function Still() {
  const q = useSearchParams();
  const color = q.get("color");
  return (
    <div id="still" className="fixed inset-0 z-50" style={{ background: "transparent" }}>
      <style>{"html,body{background:transparent!important} header, footer, nav, nextjs-portal{display:none!important}"}</style>
      <SceneCanvas label="" animate={false} camera={{ position: [7.4, 2.0, 6.0], fov: 19 }} className="h-dvh w-dvw">
        <Light />
        <F1Car livery={liveryFor(q.get("team"), color ? `#${color}` : null)} number={null} code={null} compound="SOFT" detail="high" />
      </SceneCanvas>
    </div>
  );
}

export default function StillPage() {
  return <Suspense><Still /></Suspense>;
}
