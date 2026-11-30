import { useMemo } from "react";
import type { XY } from "../types";

/** Rotate circuit coordinates so the track appears in its familiar orientation. */
export function rotatePoints({ x, y }: XY, degrees: number): XY {
  const a = (degrees * Math.PI) / 180;
  const cos = Math.cos(a);
  const sin = Math.sin(a);
  return {
    x: x.map((xi, i) => xi * cos - y[i] * sin),
    y: x.map((xi, i) => xi * sin + y[i] * cos),
  };
}

interface Props {
  outline: XY;
  rotation: number;
  color?: string;
  strokeWidth?: number;
  className?: string;
}

/** A circuit drawn as a single closed line, scaled to fit its box. */
export function TrackOutline({ outline, rotation, color = "currentColor", strokeWidth = 3, className }: Props) {
  const { d, viewBox } = useMemo(() => {
    const p = rotatePoints(outline, rotation);
    const minX = Math.min(...p.x);
    const maxX = Math.max(...p.x);
    const minY = Math.min(...p.y);
    const maxY = Math.max(...p.y);
    const pad = Math.max(maxX - minX, maxY - minY) * 0.06;
    // SVG y grows downwards, so flip y.
    const d = p.x.map((xi, i) => `${i ? "L" : "M"}${xi.toFixed(0)} ${(-p.y[i]).toFixed(0)}`).join("") + "Z";
    const viewBox = `${minX - pad} ${-maxY - pad} ${maxX - minX + 2 * pad} ${maxY - minY + 2 * pad}`;
    return { d, viewBox };
  }, [outline, rotation]);

  return (
    <svg className={className} viewBox={viewBox} preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
