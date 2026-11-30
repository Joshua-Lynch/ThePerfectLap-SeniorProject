import { useMemo, type ReactNode } from "react";
import { pathOf, type Projection } from "../lib/geometry";
import type { Analysis, XY } from "../types";

export interface Car {
  x: number;
  y: number;
  color: string;
  label: string;
}

export interface ExtraLine {
  xy: XY;
  color: string;
  width?: number;
  dashed?: boolean;
  opacity?: number;
}

interface Props {
  a: Analysis;
  proj: Projection;
  /** Per-point colours along the track (e.g. a speed map). Omit for a plain track. */
  colors?: string[];
  lines?: ExtraLine[];
  cars?: Car[];
  /** Point to highlight, by index into the track arrays (shared chart cursor). */
  cursor?: number | null;
  /** A range of track indices to emphasise, e.g. a simulator pass sweeping along. */
  sweep?: { from: number; to: number; color: string } | null;
  showCorners?: boolean;
  className?: string;
  children?: ReactNode;
}

export function TrackMap({ a, proj, colors, lines, cars, cursor, sweep, showCorners = true, className, children }: Props) {
  const g = a.geometry;
  const center = useMemo(() => proj.line(g.center), [proj, g.center]);
  const scale = Math.max(proj.width, proj.height) / 1000; // stroke widths relative to map size

  const ribbon = useMemo(() => {
    const l = proj.line(g.left);
    const r = proj.line(g.right);
    const xs = [...l.x, ...Array.from(r.x).reverse()];
    const ys = [...l.y, ...Array.from(r.y).reverse()];
    return pathOf(xs, ys, true, 1);
  }, [proj, g.left, g.right]);

  // Group consecutive points with the same (bucketed) colour into one path each.
  const coloured = useMemo(() => {
    if (!colors) return [];
    const out: { d: string; color: string }[] = [];
    let current = "";
    let d = "";
    const n = center.x.length;
    for (let i = 0; i < n; i++) {
      const key = colors[i];
      const seg = `${center.x[i].toFixed(1)} ${center.y[i].toFixed(1)}`;
      if (key !== current) {
        if (d) out.push({ d: d + `L${seg}`, color: current });
        d = `M${seg}`;
        current = key;
      } else d += `L${seg}`;
    }
    if (d) out.push({ d: d + `L${center.x[0].toFixed(1)} ${center.y[0].toFixed(1)}`, color: current });
    return out;
  }, [colors, center]);

  const extra = useMemo(
    () =>
      (lines ?? []).map((l) => {
        const p = proj.line(l.xy);
        return { ...l, d: pathOf(p.x, p.y, true, 2) };
      }),
    [lines, proj],
  );

  const sweepPath = useMemo(() => {
    if (!sweep) return null;
    const from = Math.max(0, Math.min(sweep.from, sweep.to));
    const to = Math.min(center.x.length - 1, Math.max(sweep.from, sweep.to));
    return pathOf(center.x.subarray(from, to + 1), center.y.subarray(from, to + 1));
  }, [sweep, center]);

  return (
    <svg className={className} viewBox={proj.viewBox} preserveAspectRatio="xMidYMid meet" role="img" aria-label={`Map of ${a.track.circuit}`}>
      <path d={ribbon} className="track-ribbon" fillRule="evenodd" />
      {colors ? (
        coloured.map((s, i) => (
          <path key={i} d={s.d} stroke={s.color} strokeWidth={5 * scale} fill="none" strokeLinecap="round" />
        ))
      ) : (
        <path d={pathOf(center.x, center.y, true, 2)} className="track-center" strokeWidth={2.5 * scale} />
      )}
      {extra.map((l, i) => (
        <path
          key={i}
          d={l.d}
          fill="none"
          stroke={l.color}
          strokeWidth={(l.width ?? 2) * scale}
          strokeDasharray={l.dashed ? `${8 * scale} ${6 * scale}` : undefined}
          strokeOpacity={l.opacity ?? 1}
          strokeLinejoin="round"
        />
      ))}
      {sweepPath && sweep && (
        <path d={sweepPath} fill="none" stroke={sweep.color} strokeWidth={9 * scale} strokeLinecap="round" strokeOpacity={0.9} />
      )}
      {showCorners &&
        a.corners.map((c) => {
          const [px, py] = proj.point(c.x, c.y);
          return (
            <text key={c.label} x={px} y={py} className="corner-label" fontSize={13 * scale} dy={-9 * scale} textAnchor="middle">
              {c.label}
            </text>
          );
        })}
      <circle cx={center.x[0]} cy={center.y[0]} r={5 * scale} className="start-line" />
      {cursor != null && (
        <circle cx={center.x[cursor]} cy={center.y[cursor]} r={9 * scale} className="map-cursor" strokeWidth={2.5 * scale} />
      )}
      {cars?.map((car) => {
        const [px, py] = proj.point(car.x, car.y);
        return (
          <g key={car.label}>
            <circle cx={px} cy={py} r={14 * scale} fill={car.color} opacity={0.25} />
            <circle cx={px} cy={py} r={8 * scale} fill={car.color} stroke="#fff" strokeWidth={2 * scale} />
          </g>
        );
      })}
      {children}
    </svg>
  );
}
