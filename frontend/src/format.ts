/** 89.708 -> "1:29.708" */
export function lapTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds - m * 60;
  return m > 0 ? `${m}:${s.toFixed(3).padStart(6, "0")}` : s.toFixed(3);
}

/** -4.363 -> "−4.363s" (true minus sign, always signed) */
export function delta(seconds: number): string {
  const sign = seconds < 0 ? "−" : "+";
  return `${sign}${Math.abs(seconds).toFixed(3)}s`;
}

export const km = (metres: number) => `${(metres / 1000).toFixed(3)} km`;
