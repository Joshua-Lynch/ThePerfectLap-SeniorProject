import type { XY } from "../types";

/** Maps circuit coordinates (metres) to SVG coordinates, rotated to the usual orientation. */
export interface Projection {
  viewBox: string;
  width: number;
  height: number;
  /** Projected x/y arrays for a line in circuit coordinates. */
  line: (xy: XY) => { x: Float64Array; y: Float64Array };
  point: (x: number, y: number) => [number, number];
}

export function makeProjection(outline: XY, rotationDeg: number, padFraction = 0.06): Projection {
  const a = (rotationDeg * Math.PI) / 180;
  const cos = Math.cos(a);
  const sin = Math.sin(a);
  // Rotate, then flip y because SVG y grows downwards.
  const point = (x: number, y: number): [number, number] => [x * cos - y * sin, -(x * sin + y * cos)];

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (let i = 0; i < outline.x.length; i++) {
    const [px, py] = point(outline.x[i], outline.y[i]);
    minX = Math.min(minX, px);
    maxX = Math.max(maxX, px);
    minY = Math.min(minY, py);
    maxY = Math.max(maxY, py);
  }
  const pad = Math.max(maxX - minX, maxY - minY) * padFraction;
  const width = maxX - minX + 2 * pad;
  const height = maxY - minY + 2 * pad;

  const line = ({ x, y }: XY) => {
    const px = new Float64Array(x.length);
    const py = new Float64Array(x.length);
    for (let i = 0; i < x.length; i++) [px[i], py[i]] = point(x[i], y[i]);
    return { x: px, y: py };
  };

  return { viewBox: `${minX - pad} ${minY - pad} ${width} ${height}`, width, height, line, point };
}

/** SVG path through projected points, optionally closed. */
export function pathOf(x: ArrayLike<number>, y: ArrayLike<number>, close = false, stride = 1): string {
  let d = "";
  for (let i = 0; i < x.length; i += stride) d += `${i ? "L" : "M"}${x[i].toFixed(1)} ${y[i].toFixed(1)}`;
  return close ? d + "Z" : d;
}

/** Index of the first element >= value in a sorted array. */
export function searchSorted(arr: ArrayLike<number>, value: number): number {
  let lo = 0;
  let hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] < value) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/** Position along a line at time t, interpolating between samples. */
export function positionAtTime(
  cumTime: number[],
  x: ArrayLike<number>,
  y: ArrayLike<number>,
  t: number,
): { x: number; y: number; index: number } {
  const n = cumTime.length;
  if (t <= 0) return { x: x[0], y: y[0], index: 0 };
  if (t >= cumTime[n - 1]) return { x: x[n - 1], y: y[n - 1], index: n - 1 };
  const i = Math.max(1, searchSorted(cumTime, t));
  const f = (t - cumTime[i - 1]) / Math.max(cumTime[i] - cumTime[i - 1], 1e-9);
  return { x: x[i - 1] + (x[i] - x[i - 1]) * f, y: y[i - 1] + (y[i] - y[i - 1]) * f, index: f < 0.5 ? i - 1 : i };
}

/** Value at time t of a per-point series, linearly interpolated. */
export function valueAtTime(cumTime: number[], values: number[], t: number): number {
  const i = Math.min(Math.max(1, searchSorted(cumTime, t)), cumTime.length - 1);
  const f = Math.min(Math.max((t - cumTime[i - 1]) / Math.max(cumTime[i] - cumTime[i - 1], 1e-9), 0), 1);
  return values[i - 1] + (values[i] - values[i - 1]) * f;
}
