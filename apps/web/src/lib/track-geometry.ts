export type Point = [number, number];

const fmt = (v: number) => String(Math.round(v * 100) / 100);

/** Fit x/y into a `size` square (minus `padding`), keeping the aspect ratio; SVG Y points down, so flip it. */
export function normalizeTrack(x: number[], y: number[], size: number, padding: number): { points: Point[]; path: string } {
  const n = Math.min(x.length, y.length);
  if (n === 0) return { points: [], path: "" };
  const xs = x.slice(0, n);
  const ys = y.slice(0, n);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const w = Math.max(...xs) - minX;
  const h = Math.max(...ys) - minY;
  const span = Math.max(w, h);
  const scale = span === 0 ? 0 : (size - 2 * padding) / span; // a single spot collapses to the centre
  const offX = (size - w * scale) / 2;
  const offY = (size - h * scale) / 2;
  const points = xs.map((v, i): Point => [offX + (v - minX) * scale, size - (offY + (ys[i]! - minY) * scale)]);
  const path = n < 2 ? "" : points.map(([px, py], i) => `${i === 0 ? "M" : "L"}${fmt(px)},${fmt(py)}`).join("");
  return { points, path };
}

/** Position at a (possibly fractional) index, clamped to the ends. */
export function pointAt(points: Point[], index: number): Point | null {
  if (points.length === 0) return null;
  const i = Math.min(Math.max(index, 0), points.length - 1);
  const lo = Math.floor(i);
  const hi = Math.min(lo + 1, points.length - 1);
  const f = i - lo;
  const [ax, ay] = points[lo]!;
  const [bx, by] = points[hi]!;
  return [ax + (bx - ax) * f, ay + (by - ay) * f];
}

/** Linearly stretch `values` to `n` points by fraction of the lap (track and compare grids differ in length). */
export function resample(values: number[], n: number): number[] {
  if (values.length === 0) return [];
  if (n === 1) return [values[0]!];
  return Array.from({ length: n }, (_, i) => {
    const pos = (i * (values.length - 1)) / (n - 1);
    const lo = Math.floor(pos);
    const hi = Math.min(lo + 1, values.length - 1);
    return values[lo]! + (values[hi]! - values[lo]!) * (pos - lo);
  });
}

/** Fractional index where a non-decreasing series (a lap's time_s) reaches `v`, clamped to the ends. */
export function indexAtValue(series: number[], v: number): number {
  const n = series.length;
  if (n === 0 || v <= series[0]!) return 0;
  if (v >= series[n - 1]!) return n - 1;
  let lo = 0;
  let hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (series[mid]! <= v) lo = mid;
    else hi = mid;
  }
  const step = series[hi]! - series[lo]!;
  return lo + (step === 0 ? 0 : (v - series[lo]!) / step);
}

/** Value of `series` at a fractional index, clamped to the ends. */
export function valueAt(series: number[], index: number): number {
  if (series.length === 0) return 0;
  const i = Math.min(Math.max(index, 0), series.length - 1);
  const lo = Math.floor(i);
  const hi = Math.min(lo + 1, series.length - 1);
  return series[lo]! + (series[hi]! - series[lo]!) * (i - lo);
}
