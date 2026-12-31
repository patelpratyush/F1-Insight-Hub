import { Matrix4, Quaternion, Vector3, type PerspectiveCamera } from "three";
import { HALF_ROAD_M } from "../circuit/circuit-geometry";
import type { CircuitLine, Pose } from "../circuit/circuit-line";
import type { CameraMode } from "./modes";

export interface Subject {
  progress_m: number;
  left: number;
  pose: Pose;
  speed_kph: number;
}

export interface Shot {
  eye: Vector3;
  look: Vector3;
  up: Vector3;
  fov: number;
}

const UP = new Vector3(0, 1, 0);
const NORTH = new Vector3(0, 0, -1);
const BLEND_S = 0.7;

/** Where fixed cameras stand: outside every detected corner, and along any stretch longer than 450 m between them. */
export function tracksidePosts(line: CircuitLine): { s: number; side: 1 | -1 }[] {
  const posts: { s: number; side: 1 | -1 }[] = line.source.corners.map((c) => ({ s: c.apex_m, side: c.direction === "left" ? -1 : 1 }));
  if (posts.length === 0) posts.push({ s: 0, side: 1 });
  posts.sort((p, q) => p.s - q.s);
  const all = [...posts];
  posts.forEach((p, i) => {
    const next = posts[i + 1]?.s ?? posts[0]!.s + line.length;
    const extra = Math.floor((next - p.s) / 450);
    for (let k = 1; k <= extra; k++) all.push({ s: (p.s + ((next - p.s) * k) / (extra + 1)) % line.length, side: p.side });
  });
  return all.sort((p, q) => p.s - q.s);
}

/**
 * Works out the shot for one car. Every mode but the free camera is a function of where the car is on the
 * circuit, so pausing, seeking and slow motion need no special care: there is no lag to catch up.
 */
export class CameraRig {
  private mode: CameraMode | null = null;
  private blend = 1;
  private readonly fromOffset = new Vector3();
  private readonly fromTurn = new Quaternion();
  private readonly posts;
  private readonly shot: Shot = { eye: new Vector3(), look: new Vector3(), up: new Vector3(), fov: 50 };
  private readonly spot: Pose = { x: 0, y: 0, z: 0, heading: 0, slope: 0 };
  private readonly car = new Vector3();
  private readonly lastCar = new Vector3();
  private readonly matrix = new Matrix4();
  private readonly turn = new Quaternion();

  constructor(private readonly line: CircuitLine) {
    this.posts = tracksidePosts(line);
  }

  private at(s: number, left: number, up: number, out: Vector3) {
    this.line.poseAt(s, left, this.spot);
    return out.set(this.spot.x, this.spot.y + up, this.spot.z);
  }

  /** A point in the car's own frame: metres ahead, up, and to its left. */
  private onCar(p: Pose, ahead: number, up: number, left: number, out: Vector3) {
    const [c, s] = [Math.cos(p.heading), Math.sin(p.heading)];
    const flat = ahead * Math.cos(p.slope) - up * Math.sin(p.slope);
    const rise = ahead * Math.sin(p.slope) + up * Math.cos(p.slope);
    return out.set(p.x + flat * c - left * s, p.y + rise, p.z - flat * s - left * c);
  }

  /** The nearest post, preferring the one ahead so the car comes towards the camera. */
  private post(s: number) {
    let best = this.posts[0]!;
    let cost = Infinity;
    for (const p of this.posts) {
      const ahead = ((p.s - s) % this.line.length + this.line.length) % this.line.length;
      const behind = this.line.length - ahead;
      const c = Math.min(ahead, behind * 2.4);
      if (c < cost) [best, cost] = [p, c];
    }
    return best;
  }

  compose(mode: CameraMode, c: Subject, seconds: number, aspect: number, reduced: boolean): Shot {
    const { shot } = this;
    const s = c.progress_m;
    shot.up.copy(UP);
    const tall = aspect < 1 ? 1.25 : 1; // a phone held upright sees less to the sides
    switch (mode) {
      case "onboard":
        this.onCar(c.pose, -1.02, 1.32, 0, shot.eye);
        this.at(s + 24, c.left * 0.6, 0.2, shot.look);
        this.onCar(c.pose, 22, 0.1, 0, this.car);
        shot.look.lerp(this.car, 0.72); // mostly the car's nose, a little into the corner
        shot.fov = 60 * (tall > 1 ? 1.15 : 1);
        break;
      case "trackside": {
        const p = this.post(s);
        this.at(p.s, p.side * (HALF_ROAD_M + 6.5), 3.1, shot.eye);
        this.onCar(c.pose, 0.3, 0.5, 0, shot.look);
        shot.fov = Math.max(7, Math.min(48, (2 * Math.atan(5.2 / Math.max(6, shot.eye.distanceTo(shot.look))) * 180) / Math.PI)) * tall;
        break;
      }
      case "helicopter":
        // Follows the road's general direction rather than each kink.
        this.at(s - 62, 0, 0, shot.eye);
        this.car.set(c.pose.x, c.pose.y, c.pose.z);
        shot.eye.sub(this.car).setY(0);
        if (shot.eye.lengthSq() < 1) shot.eye.set(-1, 0, 0);
        shot.eye.setLength(34 * tall).add(this.car);
        shot.eye.y = c.pose.y + 25 * tall;
        this.at(s + 16, 0, 0, shot.look);
        shot.look.lerp(this.car, 0.45);
        shot.fov = 40;
        break;
      case "top":
        shot.eye.set(c.pose.x, c.pose.y + 170, c.pose.z);
        shot.look.set(c.pose.x, c.pose.y, c.pose.z);
        shot.up.copy(NORTH);
        shot.fov = 42;
        break;
      case "orbit": {
        const angle = 2.45 + (reduced ? 0 : seconds * 0.16);
        const r = 5.9 * tall;
        this.onCar(c.pose, Math.cos(angle) * r, 1.15 + 0.35 * Math.sin(angle * 0.7), Math.sin(angle) * r * 0.86, shot.eye);
        this.onCar(c.pose, -0.2, 0.45, 0, shot.look);
        shot.fov = 44;
        break;
      }
      default:
        this.at(s - 8.6 * tall, c.left, 2.35, shot.eye);
        this.at(s + 7, c.left, 0.75, shot.look);
        this.onCar(c.pose, 2.5, 0.6, 0, this.car);
        shot.look.lerp(this.car, 0.45);
        shot.fov = (reduced ? 54 : 49 + (c.speed_kph / 330) * 10) * (tall > 1 ? 1.1 : 1);
    }
    return shot;
  }

  /** Moves the camera. True while it is still easing between two modes and needs more frames. */
  aim(camera: PerspectiveCamera, mode: CameraMode, c: Subject, seconds: number, dt: number, reduced: boolean): boolean {
    if (mode === "free") {
      this.mode = mode;
      return false; // the pointer controls own the camera
    }
    const shot = this.compose(mode, c, seconds, camera.aspect, reduced);
    this.car.set(c.pose.x, c.pose.y, c.pose.z);
    if (this.mode !== mode) {
      this.blend = this.mode === null || reduced || this.mode === "trackside" || mode === "trackside" ? 1 : 0;
      this.fromOffset.copy(camera.position).sub(this.lastCar);
      this.fromTurn.copy(camera.quaternion);
      this.mode = mode;
    }
    this.lastCar.copy(this.car);
    this.matrix.lookAt(shot.eye, shot.look, shot.up);
    this.turn.setFromRotationMatrix(this.matrix);
    let fov = shot.fov;
    if (this.blend < 1) {
      this.blend = Math.min(1, this.blend + Math.min(dt, 0.05) / BLEND_S);
      const k = this.blend * this.blend * (3 - 2 * this.blend);
      shot.eye.lerp(this.fromOffset.clone().add(this.car), 1 - k);
      this.turn.slerp(this.fromTurn, 1 - k);
      fov = camera.fov + (shot.fov - camera.fov) * k;
    }
    camera.position.copy(shot.eye);
    camera.quaternion.copy(this.turn);
    if (Math.abs(camera.fov - fov) > 0.01) {
      camera.fov = fov;
      camera.updateProjectionMatrix();
    }
    return this.blend < 1;
  }
}
