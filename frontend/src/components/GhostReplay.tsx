import { useEffect, useMemo, useRef, useState } from "react";
import { HUMAN, MACHINE, RAMP_CSS, bucketedColors } from "../lib/colors";
import { positionAtTime, valueAtTime, type Projection } from "../lib/geometry";
import { lapTime } from "../format";
import type { Analysis } from "../types";
import { TrackMap } from "./TrackMap";

interface Props {
  a: Analysis;
  proj: Projection;
  cursor: number | null;
}

const RATES = [0.5, 1, 2, 4];

/** Both laps replayed in real time on the map, with a live timing HUD. */
export function GhostReplay({ a, proj, cursor }: Props) {
  const tr = a.traces;
  const end = Math.max(tr.human_time_s.at(-1)!, tr.ai_time_s.at(-1)!);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [rate, setRate] = useState(1);
  const last = useRef<number | null>(null);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = (now: number) => {
      const dt = last.current == null ? 0 : (now - last.current) / 1000;
      last.current = now;
      setT((prev) => {
        const next = prev + dt * rate;
        if (next >= end) {
          setPlaying(false);
          return end;
        }
        return next;
      });
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      last.current = null;
    };
  }, [playing, rate, end]);

  const colors = useMemo(() => {
    const v = tr.ai_speed_kmh;
    return bucketedColors(v, Math.min(...v), Math.max(...v));
  }, [tr.ai_speed_kmh]);
  const lines = useMemo(() => [{ xy: a.geometry.ai_line, color: "#ffffff", width: 1, opacity: 0.35 }], [a.geometry.ai_line]);

  const human = positionAtTime(tr.human_time_s, a.geometry.center.x, a.geometry.center.y, t);
  const ai = positionAtTime(tr.ai_time_s, a.geometry.ai_line.x, a.geometry.ai_line.y, t);
  const dHuman = valueAtTime(tr.human_time_s, tr.distance_m, t);
  const dAi = valueAtTime(tr.ai_time_s, tr.distance_m, t);
  // Interval: how long after the machine the driver reaches the machine's current spot.
  const interval = t >= tr.ai_time_s.at(-1)! ? tr.human_time_s.at(-1)! - tr.ai_time_s.at(-1)! : valueAtTime(tr.distance_m, tr.human_time_s, dAi) - t;
  const aiMode = mode(a, ai.index);

  const toggle = () => {
    if (t >= end) setT(0);
    setPlaying((p) => !p);
  };

  return (
    <div className="replay">
      <div className="replay-map">
        <TrackMap
          a={a}
          proj={proj}
          colors={colors}
          lines={lines}
          cursor={cursor}
          cars={[
            { ...human, color: HUMAN, label: "human" },
            { ...ai, color: MACHINE, label: "machine" },
          ]}
          className="map-svg"
        />
        <div className="map-legend">
          <span className="muted small">Simulated speed</span>
          <span className="ramp" style={{ background: RAMP_CSS }} />
          <span className="muted small">
            {Math.round(Math.min(...tr.ai_speed_kmh))}–{Math.round(Math.max(...tr.ai_speed_kmh))} km/h
          </span>
        </div>
      </div>

      <aside className="hud">
        <div className="hud-clock">
          <span className="muted small">Lap time</span>
          <span className="hud-time">{lapTime(t)}</span>
        </div>

        <div className="hud-car" style={{ borderColor: HUMAN }}>
          <div className="hud-car-head">
            <span>
              <i className="dot" style={{ background: HUMAN }} />
              {a.reference.driver_name}
            </span>
            <span className="muted small">{a.reference.team}</span>
          </div>
          <div className="hud-figures">
            <Figure label="Speed" value={`${Math.round(valueAtTime(tr.human_time_s, tr.human_speed_kmh, t))}`} unit="km/h" />
            <Figure label="Gear" value={`${Math.round(valueAtTime(tr.human_time_s, tr.gear, t))}`} />
            <Figure label="Distance" value={`${Math.round(dHuman)}`} unit="m" />
          </div>
          <Bar label="Throttle" value={valueAtTime(tr.human_time_s, tr.throttle_pct, t) / 100} color="#19c37d" />
          <Bar label="Brake" value={valueAtTime(tr.human_time_s, tr.brake, t)} color="#ff6b3d" />
        </div>

        <div className="hud-car" style={{ borderColor: MACHINE }}>
          <div className="hud-car-head">
            <span>
              <i className="dot" style={{ background: MACHINE }} />
              The Machine
            </span>
            <span className={`mode mode-${aiMode.key}`}>{aiMode.label}</span>
          </div>
          <div className="hud-figures">
            <Figure label="Speed" value={`${Math.round(valueAtTime(tr.ai_time_s, tr.ai_speed_kmh, t))}`} unit="km/h" />
            <Figure label="Ahead by" value={`${Math.max(0, Math.round(dAi - dHuman))}`} unit="m" />
            <Figure label="Interval" value={interval.toFixed(2)} unit="s" />
          </div>
        </div>

        <div className="controls">
          <button className="play" onClick={toggle} aria-label={playing ? "Pause" : "Play"}>
            {playing ? "❚❚" : "▶"}
          </button>
          <input
            type="range"
            min={0}
            max={end}
            step={0.01}
            value={t}
            onChange={(e) => setT(Number(e.target.value))}
            aria-label="Replay position"
            className="scrubber"
          />
          <div className="rates" role="group" aria-label="Playback speed">
            {RATES.map((r) => (
              <button key={r} className={r === rate ? "active" : ""} onClick={() => setRate(r)}>
                {r}×
              </button>
            ))}
          </div>
        </div>
      </aside>
    </div>
  );
}

function Figure({ label, value, unit }: { label: string; value: string; unit?: string }) {
  return (
    <div className="figure">
      <span className="muted small">{label}</span>
      <span className="figure-value">
        {value}
        {unit && <small> {unit}</small>}
      </span>
    </div>
  );
}

function Bar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="bar">
      <span className="muted small">{label}</span>
      <span className="bar-track">
        <span className="bar-fill" style={{ width: `${Math.min(Math.max(value, 0), 1) * 100}%`, background: color }} />
      </span>
    </div>
  );
}

/** Which limit the simulated car is on at a point: braking, accelerating, or cornering. */
export function mode(a: Analysis, i: number): { key: "brake" | "accel" | "corner"; label: string } {
  const tr = a.traces;
  const v = tr.ai_speed_kmh[i];
  if (tr.ai_brake_kmh[i] < tr.ai_accel_kmh[i] - 0.5) return { key: "brake", label: "Braking" };
  if (v >= tr.ai_corner_limit_kmh[i] - 1) return { key: "corner", label: "Cornering limit" };
  return { key: "accel", label: "Full throttle" };
}
