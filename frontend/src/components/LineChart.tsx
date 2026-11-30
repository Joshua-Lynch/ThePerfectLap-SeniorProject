import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { searchSorted } from "../lib/geometry";

export interface Series {
  values: number[];
  color: string;
  label: string;
  width?: number;
  dashed?: boolean;
  opacity?: number;
  /** Only draw points whose x lies in [from, to] (used to animate a sweep). */
  reveal?: [number, number];
}

export interface Band {
  from: number;
  to: number;
  color: string;
}

interface Props {
  x: number[];
  series: Series[];
  height?: number;
  yLabel: string;
  yDomain?: [number, number];
  xLabel?: string;
  /** Highlight the point under this x index (shared with other charts and the map). */
  cursor?: number | null;
  onCursor?: (index: number | null) => void;
  bands?: Band[];
  zeroLine?: boolean;
  formatValue?: (v: number) => string;
  children?: ReactNode;
}

const M = { top: 12, right: 16, bottom: 28, left: 52 };
const MAX_POINTS = 1400;

export function LineChart({
  x,
  series,
  height = 220,
  yLabel,
  yDomain,
  xLabel = "Distance (m)",
  cursor,
  onCursor,
  bands,
  zeroLine,
  formatValue = (v) => v.toFixed(0),
}: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  // Draw at the container's real pixel width so text and lines keep their size.
  const [W, setW] = useState(800);
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setW(Math.max(280, Math.round(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const active = cursor ?? hover;
  const H = height;
  const plotW = W - M.left - M.right;
  const plotH = H - M.top - M.bottom;
  const x0 = x[0];
  const x1 = x[x.length - 1];

  const [y0, y1] = useMemo(() => {
    if (yDomain) return yDomain;
    let lo = Infinity;
    let hi = -Infinity;
    for (const s of series) for (const v of s.values) (lo = Math.min(lo, v)), (hi = Math.max(hi, v));
    const pad = (hi - lo) * 0.06 || 1;
    return [lo - pad, hi + pad];
  }, [series, yDomain]);

  const sx = (v: number) => M.left + ((v - x0) / (x1 - x0)) * plotW;
  const sy = (v: number) => M.top + (1 - (Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0)) * plotH;
  const stride = Math.max(1, Math.floor(x.length / MAX_POINTS));

  const paths = series.map((s) => {
    let d = "";
    let started = false;
    for (let i = 0; i < x.length; i += stride) {
      if (s.reveal && (x[i] < s.reveal[0] || x[i] > s.reveal[1])) {
        started = false;
        continue;
      }
      d += `${started ? "L" : "M"}${sx(x[i]).toFixed(1)} ${sy(s.values[i]).toFixed(1)}`;
      started = true;
    }
    return d;
  });

  const yTicks = niceTicks(y0, y1, 4);
  const xTicks = niceTicks(x0, x1, Math.max(3, Math.floor(W / 110)));

  const handleMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = svgRef.current!.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const xv = x0 + ((px - M.left) / plotW) * (x1 - x0);
    const idx = Math.min(Math.max(searchSorted(x, xv), 0), x.length - 1);
    setHover(idx);
    onCursor?.(idx);
  };
  const handleLeave = () => {
    setHover(null);
    onCursor?.(null);
  };

  return (
    <div className="chart" ref={boxRef}>
      <div className="chart-legend">
        {series.map((s) => (
          <span key={s.label}>
            <i style={{ background: s.color, opacity: s.opacity ?? 1 }} />
            {s.label}
            {active != null && <b>{formatValue(s.values[active])}</b>}
          </span>
        ))}
      </div>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        width={W}
        height={H}
        className="chart-svg"
        onPointerMove={handleMove}
        onPointerLeave={handleLeave}
        role="img"
        aria-label={`${yLabel} by ${xLabel}`}
      >
        {bands?.map((b, i) => (
          <rect key={i} x={sx(b.from)} y={M.top} width={Math.max(sx(b.to) - sx(b.from), 0.5)} height={plotH} fill={b.color} />
        ))}
        {yTicks.map((t) => (
          <g key={`y${t}`}>
            <line x1={M.left} x2={W - M.right} y1={sy(t)} y2={sy(t)} className="grid" />
            <text x={M.left - 8} y={sy(t)} className="tick" textAnchor="end" dominantBaseline="middle">
              {formatTick(t)}
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={`x${t}`} x={sx(t)} y={H - 8} className="tick" textAnchor="middle">
            {formatTick(t)}
          </text>
        ))}
        <text x={14} y={M.top + plotH / 2} className="axis-label" transform={`rotate(-90 14 ${M.top + plotH / 2})`} textAnchor="middle">
          {yLabel}
        </text>
        {zeroLine && <line x1={M.left} x2={W - M.right} y1={sy(0)} y2={sy(0)} className="zero" />}
        {series.map((s, i) => (
          <path
            key={s.label}
            d={paths[i]}
            fill="none"
            stroke={s.color}
            strokeWidth={s.width ?? 2}
            strokeDasharray={s.dashed ? "6 5" : undefined}
            strokeOpacity={s.opacity ?? 1}
            strokeLinejoin="round"
          />
        ))}
        {active != null && (
          <g>
            <line x1={sx(x[active])} x2={sx(x[active])} y1={M.top} y2={M.top + plotH} className="cursor" />
            {series.map((s) => (
              <circle key={s.label} cx={sx(x[active])} cy={sy(s.values[active])} r={4} fill={s.color} />
            ))}
          </g>
        )}
      </svg>
    </div>
  );
}

function niceTicks(lo: number, hi: number, count: number): number[] {
  const span = hi - lo;
  if (!(span > 0)) return [lo];
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count + 1) ?? raw;
  const ticks = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) ticks.push(Number(t.toFixed(6)));
  return ticks;
}

function formatTick(t: number): string {
  if (Math.abs(t) >= 1000) return `${(t / 1000).toFixed(t % 1000 === 0 ? 0 : 1)}k`;
  return Number.isInteger(t) ? String(t) : t.toFixed(1);
}
