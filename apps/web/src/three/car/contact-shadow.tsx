"use client";

import { CanvasTexture, NoColorSpace } from "three";

const LENGTH = 7.2;
const WIDTH = 3.4;
let texture: CanvasTexture | null = null;

/** The soft shade a car throws straight down: dark under the floor, darkest where the tyres touch. */
export function shade(): CanvasTexture {
  if (texture) return texture;
  const k = 128;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(LENGTH * k);
  canvas.height = Math.round(WIDTH * k);
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const blot = (x: number, z: number, length: number, width: number, blur: number, strength: number) => {
      ctx.filter = `blur(${blur * k}px)`;
      ctx.fillStyle = `rgba(255,255,255,${strength})`;
      ctx.beginPath();
      ctx.roundRect((x + LENGTH / 2 - length / 2) * k, (z + WIDTH / 2 - width / 2) * k, length * k, width * k, 0.12 * k);
      ctx.fill();
    };
    blot(-0.05, 0, 4.9, 1.5, 0.22, 0.5); // the whole car. x is measured from the car's middle
    blot(-0.45, 0, 3.2, 1.45, 0.08, 0.55); // the floor
    blot(2.45, 0, 0.55, 1.85, 0.12, 0.35); // front wing
    for (const side of [-1, 1]) {
      blot(1.78, side * 0.835, 0.34, 0.3, 0.05, 0.85);
      blot(-1.82, side * 0.8, 0.36, 0.38, 0.05, 0.85);
    }
  }
  texture = new CanvasTexture(canvas);
  texture.colorSpace = NoColorSpace;
  return texture;
}

export function ContactShadow({ strength = 0.92 }: { strength?: number }) {
  return (
    <mesh rotation-x={-Math.PI / 2} position={[-0.465, 0.006, 0]} renderOrder={-1}>
      <planeGeometry args={[LENGTH, WIDTH]} />
      <meshBasicMaterial color="#000" alphaMap={shade()} transparent opacity={strength} depthWrite={false} toneMapped={false} polygonOffset polygonOffsetFactor={-2} polygonOffsetUnits={-2} />
    </mesh>
  );
}
