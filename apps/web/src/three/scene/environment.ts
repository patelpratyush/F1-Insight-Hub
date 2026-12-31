import { BackSide, BoxGeometry, Color, DoubleSide, Mesh, MeshBasicMaterial, PMREMGenerator, Scene, SphereGeometry, ShaderMaterial, type WebGLRenderer, type WebGLRenderTarget } from "three";

export type StudioTone = "dark" | "light";

// Softboxes round the car: width, height, x, y, z, brightness. Only ever seen as reflections.
const SOFTBOXES: [number, number, number, number, number, number][] = [
  [9, 3.2, 0, 6.5, 0.5, 7.5], // overhead bank
  [3.4, 4.2, 7, 3.6, 5, 8], // key, front right
  [3, 3, -7.5, 2.6, 5, 2.6], // fill
  [12, 0.7, 0, 4.2, -7, 13], // rim strip behind
  [0.8, 4.5, -8, 2.4, -4, 11],
  [0.8, 4.5, 8.5, 2.4, -3.5, 9],
  [12, 0.35, 0, 0.9, 8.5, 2.2], // a low line along the near flank
];

/** A photographic studio, rendered once into a reflection map. No HDR file to download. */
export function studioEnvironment(renderer: WebGLRenderer, tone: StudioTone): WebGLRenderTarget {
  const scene = new Scene();
  const box = new BoxGeometry(1, 1, 1);
  const wall = tone === "dark" ? new Color(0.2, 0.21, 0.23) : new Color(0.62, 0.63, 0.65);
  const room = new Mesh(box, new MeshBasicMaterial({ color: wall, side: BackSide }));
  room.scale.set(30, 18, 30);
  room.position.y = 8.9;
  scene.add(room);
  for (const [w, h, x, y, z, light] of SOFTBOXES) {
    const lamp = new Mesh(box, new MeshBasicMaterial({ color: new Color(light, light, light), side: DoubleSide }));
    lamp.scale.set(w, h, 0.05);
    lamp.position.set(x, y, z);
    lamp.lookAt(0, 0.5, 0);
    scene.add(lamp);
  }
  return bake(renderer, scene);
}

/** Open sky for the circuit: horizon haze, a bright patch for the sun, dark ground. */
export function skyEnvironment(renderer: WebGLRenderer): WebGLRenderTarget {
  const scene = new Scene();
  scene.add(
    new Mesh(
      new SphereGeometry(20, 32, 24),
      new ShaderMaterial({
        side: BackSide,
        vertexShader: "varying vec3 d; void main() { d = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: /* glsl */ `
          varying vec3 d;
          void main() {
            vec3 n = normalize(d);
            vec3 sky = mix(vec3(0.95, 1.0, 1.08), vec3(0.28, 0.42, 0.66), smoothstep(0.0, 0.7, n.y));
            vec3 c = mix(vec3(0.10, 0.105, 0.11), sky, smoothstep(-0.03, 0.05, n.y));
            float sun = max(dot(n, normalize(vec3(0.45, 0.75, 0.4))), 0.0);
            c += vec3(1.0, 0.94, 0.84) * (pow(sun, 400.0) * 60.0 + pow(sun, 12.0) * 0.7);
            gl_FragColor = vec4(c, 1.0);
          }`,
      }),
    ),
  );
  return bake(renderer, scene);
}

function bake(renderer: WebGLRenderer, scene: Scene): WebGLRenderTarget {
  const pmrem = new PMREMGenerator(renderer);
  const target = pmrem.fromScene(scene, 0.012);
  pmrem.dispose();
  scene.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    o.geometry.dispose();
    (o.material as MeshBasicMaterial).dispose();
  });
  return target;
}
