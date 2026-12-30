import { AdditiveBlending, Box3, CanvasTexture, Group, LinearFilter, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, ShaderMaterial, SRGBColorSpace, Vector3, type Material } from "three";
import type { CarState, Compound, Livery } from "../types";
import type { CarTemplate } from "./car-model";
import { TYRE_RADIUS_M } from "./dimensions";
import { createCarMaterials, type CarMaterials } from "./materials";



const UNSPRUNG = /^(wheel|upright)_/;
/** Parts that only exist to be uncovered in the garage. */
export const HIDDEN_PARTS = /^pu_/;
export type PartLook = "normal" | "xray" | "hidden";

/** How far each part moves when the car is taken apart, in metres (x forward, y up, z right). */
const EXPLODED: Record<string, [number, number, number]> = {
  front_wing: [1.05, 0, 0], nose: [0.55, 0.12, 0], halo: [0.1, 0.75, 0], engine_cover: [-0.25, 0.95, 0], sidepods: [0, 0.42, 0],
  floor: [0, -0.42, 0], rear_wing: [-1.0, 0.35, 0], rear_flap: [-1.0, 0.62, 0], rear_structure: [-0.75, 0, 0], exhaust: [-0.5, 0.28, 0],
  steering_wheel: [0.05, 0.95, 0], driver: [0, 1.0, 0], mirrors: [0.3, 0.55, 0], suspension_front: [0.2, 0, 0], suspension_rear: [-0.2, 0, 0],
  wheel_fl: [0.2, 0, -0.95], wheel_fr: [0.2, 0, 0.95], wheel_rl: [-0.2, 0, -0.95], wheel_rr: [-0.2, 0, 0.95],
  upright_fl: [0.2, 0, -0.45], upright_fr: [0.2, 0, 0.45], upright_rl: [-0.2, 0, -0.45], upright_rr: [-0.2, 0, 0.45],
  pu_gearbox: [-0.35, 0, 0], pu_turbo: [-0.1, 0.4, 0], pu_mgu_h: [0, 0.55, 0], pu_mgu_k: [0.1, 0, -0.55], pu_battery: [0.35, -0.1, 0], pu_fuel: [0.35, 0.3, 0],
};

const FLAP_OPEN_RAD = 0.85;
/** The steering wheel turns further than the road wheels; a display ratio, not a measured one. */
const STEERING_RATIO = 9;

export interface CarOptions {
  livery: Livery;
  number: string;
  code: string;
  compound: Compound | null;
  /** 1 solid; below 1 a see-through ghost, drawn depth first so only its nearest surfaces blend. */
  opacity?: number;
  /** A small live display on the steering wheel (onboard view). */
  display?: boolean;
}

const glowMaterial = () =>
  new ShaderMaterial({
    transparent: true, blending: AdditiveBlending, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
    uniforms: { uAt: { value: new Vector3() }, uRadius: { value: 1e3 } },
    vertexShader: "varying vec3 p; void main() { p = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: /* glsl */ `
      uniform vec3 uAt; uniform float uRadius; varying vec3 p;
      void main() { gl_FragColor = vec4(vec3(1.0, 0.68, 0.02) * 0.34 * (1.0 - smoothstep(uRadius * 0.45, uRadius, distance(p, uAt))), 1.0); }`,
  });

/** Shared by every ghost and never changed. In the see-through queue so it can't punch holes in the road. */
const depthOnly = new MeshBasicMaterial({ transparent: true, colorWrite: false });

/** One car: its own transforms and paint, everyone else's geometry. Usable without React. */
export class CarInstance {
  readonly root = new Group();
  readonly parts = new Map<string, Group>();
  private readonly sprung = new Group();
  private readonly materials: CarMaterials;
  private readonly ghosts: Material[] = [];
  private readonly pivots = new Map<string, Vector3>();
  private readonly solid = new Map<Mesh, Material>();
  private glow: { material: ShaderMaterial; meshes: Mesh[] } | null = null;
  private xray: MeshStandardMaterial | null = null;
  private display: { texture: CanvasTexture; ctx: CanvasRenderingContext2D; mesh: Mesh<PlaneGeometry, MeshBasicMaterial>; shown: string } | null = null;

  constructor(template: CarTemplate, options: CarOptions) {
    this.root.name = "car";
    this.root.userData.cars = { count: 1, detail: template.detail };
    this.materials = createCarMaterials(options.livery, options.number, options.code, options.compound);
    const opacity = options.opacity ?? 1;
    const dressed = new Map<string, Material>();
    const material = (name: string): Material => {
      const base = this.materials.get(name);
      if (opacity >= 1) return base;
      let m = dressed.get(name);
      if (!m) {
        m = name === "paint" ? base : base.clone();
        if (m !== base) this.ghosts.push(m);
        m.opacity = opacity;
        m.transparent = true;
        dressed.set(name, m);
      }
      return m;
    };
    this.root.add(this.sprung);
    for (const part of template.parts) {
      const holder = new Group();
      holder.name = part.name;
      holder.position.copy(part.pivot);
      for (const { geometry, material: name } of part.meshes) {
        const mesh = new Mesh(geometry, material(name));
        mesh.name = name;
        mesh.position.copy(part.pivot).negate();
        mesh.castShadow = opacity >= 1;
        mesh.receiveShadow = opacity >= 1;
        this.solid.set(mesh, mesh.material as Material);
        holder.add(mesh);
        if (opacity < 1) {
          mesh.renderOrder = 2;
          const depth = new Mesh(geometry, depthOnly);
          depth.name = "depth";
          depth.position.copy(mesh.position);
          depth.renderOrder = 1;
          holder.add(depth);
        }
      }
      this.pivots.set(part.name, part.pivot);
      holder.visible = !HIDDEN_PARTS.test(part.name);
      this.parts.set(part.name, holder);
      (UNSPRUNG.test(part.name) ? this.root : this.sprung).add(holder);
    }
    if (options.display) this.addDisplay();
  }

  private addDisplay() {
    const wheel = this.parts.get("steering_wheel");
    const screen = wheel?.children.find((c): c is Mesh => c instanceof Mesh && c.name === "screen");
    if (!wheel || !screen) return;
    const box = new Box3().setFromBufferAttribute(screen.geometry.getAttribute("position") as never);
    const size = box.getSize(new Vector3());
    const canvas = document.createElement("canvas");
    canvas.width = 256;
    canvas.height = 144;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const texture = new CanvasTexture(canvas);
    texture.colorSpace = SRGBColorSpace;
    texture.minFilter = LinearFilter;
    const mesh = new Mesh(new PlaneGeometry(size.z, size.z * (144 / 256)), new MeshBasicMaterial({ map: texture, toneMapped: false }));
    // The screen faces the driver: tilt the plane to match the slab it sits on.
    const tilt = Math.atan2(size.x, size.y);
    mesh.rotation.set(0, -Math.PI / 2, 0);
    mesh.rotateX(-tilt);
    mesh.position.copy(box.getCenter(new Vector3())).sub(wheel.position);
    mesh.position.x -= 0.006;
    wheel.add(mesh);
    this.display = { texture, ctx, mesh, shown: "" };
  }

  /** Copies one telemetry state onto the car. Allocation-free: it runs every frame for every car. */
  apply(state: CarState): void {
    const roll = -(state.rolled_m / TYRE_RADIUS_M) % (Math.PI * 2);
    for (const name of ["wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"]) {
      const wheel = this.parts.get(name);
      if (!wheel) continue;
      const front = name[6] === "f";
      wheel.rotation.order = "YXZ";
      wheel.rotation.y = front ? state.steer_rad : 0;
      wheel.rotation.z = roll;
    }
    for (const name of ["upright_fl", "upright_fr"]) {
      const upright = this.parts.get(name);
      if (upright) upright.rotation.y = state.steer_rad;
    }
    const steering = this.parts.get("steering_wheel");
    if (steering) steering.rotation.x = Math.max(-1.6, Math.min(1.6, -state.steer_rad * STEERING_RATIO));
    const flap = this.parts.get("rear_flap");
    if (flap) flap.rotation.z = -state.rear_flap * FLAP_OPEN_RAD;
    this.sprung.rotation.set(state.roll_rad, 0, state.pitch_rad);
    this.drawDisplay(state);
  }

  private drawDisplay(state: CarState) {
    const d = this.display;
    if (!d) return;
    const gear = state.gear === null ? "–" : state.gear === 0 ? "N" : String(state.gear);
    const speed = state.speed_kph === null ? "–" : String(Math.round(state.speed_kph));
    const lights = state.rpm === null ? 0 : Math.max(0, Math.min(12, Math.round(((state.rpm - 9000) / 3000) * 12)));
    const key = `${gear}|${speed}|${lights}`;
    if (key === d.shown) return;
    d.shown = key;
    const { ctx } = d;
    ctx.fillStyle = "#05070a";
    ctx.fillRect(0, 0, 256, 144);
    for (let i = 0; i < 12; i++) {
      ctx.fillStyle = i < lights ? (i < 4 ? "#00d26a" : i < 8 ? "#ff2a3c" : "#7a5cff") : "#1b2027";
      ctx.fillRect(10 + i * 20, 8, 15, 12);
    }
    ctx.fillStyle = "#f4f5f7";
    ctx.textAlign = "center";
    ctx.font = "700 88px sans-serif";
    ctx.fillText(gear, 80, 118);
    ctx.font = "700 44px sans-serif";
    ctx.fillText(speed, 186, 92);
    ctx.font = "400 18px sans-serif";
    ctx.fillStyle = "#a6abb6";
    ctx.fillText("km/h", 186, 116);
    d.texture.needsUpdate = true;
  }

  /** Shows, hides or ghosts each part. Used by the garage's isolate, power unit and suspension views. */
  setLooks(look: (part: string) => PartLook, wireframe = false): void {
    this.xray ??= new MeshStandardMaterial({ color: 0x9fb3c8, transparent: true, opacity: 0.07, depthWrite: false, roughness: 0.4 });
    for (const [name, holder] of this.parts) {
      const l = look(name);
      holder.visible = l !== "hidden";
      for (const mesh of holder.children) {
        const own = this.solid.get(mesh as Mesh);
        if (!own) continue;
        (mesh as Mesh).material = l === "xray" ? this.xray : wireframe ? this.wire(own) : own;
        mesh.castShadow = l === "normal" && !wireframe;
      }
    }
  }

  private readonly wires = new Map<Material, MeshBasicMaterial>();
  private wire(own: Material): MeshBasicMaterial {
    let m = this.wires.get(own);
    if (!m) {
      const color = (own as MeshStandardMaterial).color.clone().lerp(new MeshBasicMaterial({ color: 0xc9d4e4 }).color, 0.55);
      m = new MeshBasicMaterial({ color, wireframe: true, transparent: true, opacity: 0.32 });
      this.wires.set(own, m);
    }
    return m;
  }

  /**
   * Lights up the named parts by drawing them once more, additively, on top of themselves. `focus` fades
   * the light out with distance from a point, so parts that share a surface have no hard edge between them.
   */
  highlight(names: readonly string[], focus?: { at: readonly [number, number, number]; radius: number }): void {
    this.glow ??= { material: glowMaterial(), meshes: [] };
    const { uAt, uRadius } = this.glow.material.uniforms;
    uAt!.value.set(...(focus?.at ?? [0, 0, 0]));
    uRadius!.value = focus?.radius ?? 1e3;
    for (const m of this.glow.meshes) m.removeFromParent();
    this.glow.meshes = [];
    for (const name of names) {
      const holder = this.parts.get(name);
      if (!holder?.visible) continue;
      for (const child of [...holder.children]) {
        if (!this.solid.has(child as Mesh)) continue;
        const copy = new Mesh((child as Mesh).geometry, this.glow.material);
        copy.position.copy(child.position);
        holder.add(copy);
        this.glow.meshes.push(copy);
      }
    }
  }

  /** Where a part sits on the assembled car. */
  pivot(name: string): Readonly<Vector3> | undefined {
    return this.pivots.get(name);
  }

  /** 0 assembled, 1 fully apart. */
  explode(amount: number): void {
    for (const [name, holder] of this.parts) {
      const at = this.pivots.get(name)!;
      const by = EXPLODED[name];
      if (by) holder.position.set(at.x + by[0] * amount, at.y + by[1] * amount, at.z + by[2] * amount);
    }
  }

  setCompound(compound: Compound | null): void {
    this.materials.setCompound(compound);
  }

  /** Frees GPU memory only. Safe to call on a car that is used again: three.js re-uploads on demand. */
  dispose(): void {
    this.materials.dispose();
    for (const m of this.ghosts) m.dispose();
    for (const m of this.wires.values()) m.dispose();
    this.glow?.material.dispose();
    this.xray?.dispose();
    if (this.display) {
      this.display.texture.dispose();
      this.display.mesh.geometry.dispose();
      this.display.mesh.material.dispose();
    }
  }
}
