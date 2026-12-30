import { BufferAttribute, Mesh, Vector3, type BufferGeometry, type InterleavedBufferAttribute } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import type { CarDetail } from "../types";

/** `grid` is the lightest car, for scenes that show a whole field at once. */
export type ModelDetail = CarDetail | "grid";

export const CAR_URL: Record<ModelDetail, string> = {
  grid: "/models/car/car-grid.glb",
  low: "/models/car/car-low.glb",
  mid: "/models/car/car-mid.glb",
  high: "/models/car/car-high.glb",
};

export interface CarPart {
  name: string;
  /** Where the part turns or hinges, in car coordinates. */
  pivot: Vector3;
  meshes: { geometry: BufferGeometry; material: string }[];
}

export interface CarTemplate {
  detail: ModelDetail;
  parts: CarPart[];
}

function toFloat(attribute: BufferAttribute | InterleavedBufferAttribute): BufferAttribute {
  const out = new Float32Array(attribute.count * 3);
  for (let i = 0; i < attribute.count; i++) out.set([attribute.getX(i), attribute.getY(i), attribute.getZ(i)], i * 3);
  return new BufferAttribute(out, 3);
}

const cache = new Map<ModelDetail, Promise<CarTemplate>>();

/**
 * Loads the car once per level of detail. Every car on screen shares these buffers. Vertex positions are
 * in car coordinates for every part, which is what lets the livery and the carbon weave work from
 * position alone; a part is placed by a group at its pivot holding its meshes offset by minus the pivot.
 */
export function loadCar(detail: ModelDetail): Promise<CarTemplate> {
  const hit = cache.get(detail);
  if (hit) return hit;
  const loading = (async (): Promise<CarTemplate> => {
    const began = performance.now();
    const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(CAR_URL[detail]);
    gltf.scene.updateMatrixWorld(true);
    const parts = new Map<string, CarPart>();
    gltf.scene.traverse((o) => {
      if (!(o instanceof Mesh)) return;
      const [name, material] = o.name.split("__");
      if (!name || !material) return;
      const source = o.geometry as BufferGeometry;
      const geometry = source.clone();
      for (const key of ["position", "normal"]) {
        const attribute = source.getAttribute(key);
        if (attribute) geometry.setAttribute(key, toFloat(attribute));
      }
      geometry.applyMatrix4(o.matrixWorld);
      geometry.computeBoundingSphere();
      let part = parts.get(name);
      if (!part) {
        const holder = o.parent && o.parent.name === name ? o.parent : o;
        part = { name, pivot: new Vector3().setFromMatrixPosition(holder.matrixWorld), meshes: [] };
        parts.set(name, part);
      }
      part.meshes.push({ geometry, material });
      source.dispose();
    });
    if (parts.size === 0) throw new Error("The car model has no parts");
    performance.measure?.("f1:car-model", { start: began });
    return { detail, parts: [...parts.values()] };
  })();
  cache.set(detail, loading);
  loading.catch(() => cache.delete(detail)); // a failed download can be retried
  return loading;
}
