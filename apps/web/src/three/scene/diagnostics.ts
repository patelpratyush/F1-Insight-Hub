import type { BufferGeometry, Material, Object3D, Texture, WebGLRenderer } from "three";

/** Upper edges of the frame time groups, in ms: 120, 60, 40, 30, 20 and 10 frames a second. */
export const FRAME_GROUPS_MS = [8.5, 17, 25, 34, 50, 100] as const;

/** Frame times of the last `size` frames. */
export class FrameStats {
  private readonly times: Float64Array;
  private count = 0;

  constructor(size = 1200) {
    this.times = new Float64Array(size);
  }

  add(ms: number): void {
    this.times[this.count++ % this.times.length] = ms;
  }

  clear(): void {
    this.count = 0;
  }

  read() {
    const n = Math.min(this.count, this.times.length);
    if (n === 0) return null;
    const sorted = this.times.slice(0, n).sort();
    const total = sorted.reduce((a, b) => a + b, 0);
    const at = (q: number) => sorted[Math.min(n - 1, Math.floor(q * n))]!;
    // "1% low": the average rate over the slowest hundredth of the frames.
    const slowest = sorted.slice(n - Math.max(1, Math.round(n / 100)));
    const groups = new Array<number>(FRAME_GROUPS_MS.length + 1).fill(0);
    for (const t of sorted) {
      const i = FRAME_GROUPS_MS.findIndex((edge) => t <= edge);
      groups[i < 0 ? groups.length - 1 : i]!++;
    }
    return {
      frames: n,
      average_fps: (1000 * n) / total,
      low_1pct_fps: (1000 * slowest.length) / slowest.reduce((a, b) => a + b, 0),
      frame_ms: { median: at(0.5), p95: at(0.95), p99: at(0.99), worst: sorted[n - 1]! },
      distribution: groups.map((k) => k / n),
    };
  }
}

export interface PerfReport {
  scene: string;
  gpu: string;
  frames: ReturnType<FrameStats["read"]>;
  /** Time the GPU spent on a frame, where the browser reports it. */
  gpu_ms: { median: number; p95: number } | null;
  /** Time our own code took to prepare a frame. */
  cpu_ms: { median: number; p95: number } | null;
  draw_calls: number;
  triangles: number;
  geometries: number;
  textures: number;
  programs: number;
  cars: { count: number; detail: Record<string, number> };
  quality: string;
  device_pixel_ratio: number;
  drawn_at: [number, number];
  shown_at: [number, number];
  models: { file: string; kb: number; from_cache: boolean; download_ms: number }[];
  model_prepare_ms: number | null;
  scene_ready_ms: number | null;
  js_heap_mb: number | null;
  /** Worked out from buffer and texture sizes, not measured. */
  estimated_gpu_memory_mb: number;
}

const KEY = "f1:perf";

/** `?perf=1` turns the panel on for this tab, `?perf=0` turns it off again. */
export function perfWanted(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const asked = new URLSearchParams(window.location.search).get("perf");
    if (asked !== null) sessionStorage.setItem(KEY, asked === "0" ? "0" : "1");
    return sessionStorage.getItem(KEY) === "1";
  } catch {
    return false; // storage blocked
  }
}

const isTexture = (v: unknown): v is Texture => typeof v === "object" && v !== null && "isTexture" in v;

export function estimateMemory(scene: Object3D): number {
  const seen = new Set<unknown>();
  let bytes = 0;
  const once = (key: unknown, size: () => number) => {
    if (seen.has(key)) return;
    seen.add(key);
    bytes += size();
  };
  scene.traverse((o) => {
    const { geometry, material } = o as { geometry?: BufferGeometry; material?: Material | Material[] };
    if (geometry) {
      for (const a of [...Object.values(geometry.attributes), geometry.index]) if (a) once(a, () => a.array.byteLength);
    }
    for (const m of material ? [material].flat() : []) {
      for (const v of Object.values(m)) {
        const image = isTexture(v) ? (v.image as { width?: number; height?: number } | null) : null;
        if (image?.width && image.height) once(v, () => image.width! * image.height! * 4 * 1.33); // with mipmaps
      }
    }
  });
  return bytes / 1e6;
}

export function countCars(scene: Object3D): PerfReport["cars"] {
  const detail: Record<string, number> = {};
  let count = 0;
  scene.traverse((o) => {
    const cars = o.userData.cars as { count: number; detail: string } | undefined;
    if (!cars) return;
    count += cars.count;
    detail[cars.detail] = (detail[cars.detail] ?? 0) + cars.count;
  });
  return { count, detail };
}

/** What the car models cost to fetch, from the browser's own record. */
export function modelDownloads(): PerfReport["models"] {
  return (performance.getEntriesByType("resource") as PerformanceResourceTiming[])
    .filter((r) => r.name.endsWith(".glb"))
    .map((r) => ({ file: r.name.split("/").at(-1)!, kb: r.encodedBodySize / 1024, from_cache: r.transferSize === 0, download_ms: r.duration }));
}

/** The latest of our own User Timing measures with this name. */
export const measured = (name: string): number | null => performance.getEntriesByName(name, "measure").at(-1)?.duration ?? null;

export const heapMb = (): number | null => {
  const memory = (performance as { memory?: { usedJSHeapSize: number } }).memory;
  return memory ? memory.usedJSHeapSize / 1e6 : null;
};

/** Times whole frames on the GPU with EXT_disjoint_timer_query_webgl2 (Chrome and Edge on most desktops). */
export class GpuTimer {
  private readonly gl: WebGL2RenderingContext;
  private readonly ext: { TIME_ELAPSED_EXT: number; GPU_DISJOINT_EXT: number } | null;
  private readonly waiting: WebGLQuery[] = [];
  private running = false;

  constructor(renderer: WebGLRenderer) {
    this.gl = renderer.getContext() as WebGL2RenderingContext;
    this.ext = this.gl.getExtension("EXT_disjoint_timer_query_webgl2") as typeof this.ext;
  }

  start(): void {
    const query = this.ext && !this.running && this.waiting.length < 8 ? this.gl.createQuery() : null;
    if (!this.ext || !query) return;
    this.gl.beginQuery(this.ext.TIME_ELAPSED_EXT, query);
    this.waiting.push(query);
    this.running = true;
  }

  stop(): void {
    if (!this.ext || !this.running) return;
    this.gl.endQuery(this.ext.TIME_ELAPSED_EXT);
    this.running = false;
  }

  /** Results that have arrived, in ms. They come a few frames late. */
  collect(): number[] {
    const out: number[] = [];
    const { gl, ext } = this;
    if (!ext) return out;
    while (this.waiting.length > (this.running ? 1 : 0)) {
      const query = this.waiting[0]!;
      if (!gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) break;
      if (!gl.getParameter(ext.GPU_DISJOINT_EXT)) out.push(Number(gl.getQueryParameter(query, gl.QUERY_RESULT)) / 1e6);
      gl.deleteQuery(query);
      this.waiting.shift();
    }
    return out;
  }

  dispose(): void {
    this.stop();
    for (const q of this.waiting) this.gl.deleteQuery(q);
    this.waiting.length = 0;
  }
}

declare global {
  interface Window {
    /** Present only while the performance panel is on. One entry per 3D scene on the page. */
    __f1perf?: { read: () => PerfReport[]; reset: () => void };
  }
}
