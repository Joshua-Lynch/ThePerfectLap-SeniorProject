export const HUMAN = "#2f9bff";
export const MACHINE = "#e10600";
export const CORNER = "#f5b700"; // cornering limit
export const ACCEL = "#19c37d"; // acceleration pass
export const BRAKE = "#ff6b3d"; // braking pass

/** Slow-to-fast colour ramp (blue → teal → yellow → red) for speed maps. */
const RAMP = ["#3b4cc0", "#2fa4b9", "#7fd47a", "#f4d03f", "#f08c2e", "#e10600"];

export function rampColor(t: number): string {
  const c = Math.min(Math.max(t, 0), 1) * (RAMP.length - 1);
  const i = Math.min(Math.floor(c), RAMP.length - 2);
  const f = c - i;
  const a = hex(RAMP[i]);
  const b = hex(RAMP[i + 1]);
  const mix = (k: number) => Math.round(a[k] + (b[k] - a[k]) * f);
  return `rgb(${mix(0)},${mix(1)},${mix(2)})`;
}

function hex(h: string): [number, number, number] {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const RAMP_CSS = `linear-gradient(90deg, ${RAMP.join(", ")})`;

/** One colour per point, bucketed so the map can draw long same-coloured runs. */
export function bucketedColors(values: number[], lo: number, hi: number, buckets = 24): string[] {
  const palette = Array.from({ length: buckets }, (_, i) => rampColor(i / (buckets - 1)));
  return values.map((v) => palette[Math.round(Math.min(Math.max((v - lo) / (hi - lo), 0), 1) * (buckets - 1))]);
}
