import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { GhostReplay } from "../components/GhostReplay";
import { LineChart } from "../components/LineChart";
import { SimulatorExplainer } from "../components/SimulatorExplainer";
import { loadAnalysis, useLoad } from "../data";
import { delta, km, lapTime } from "../format";
import { HUMAN, MACHINE } from "../lib/colors";
import { makeProjection } from "../lib/geometry";
import type { Analysis } from "../types";

export function TrackPage() {
  const { year = "", slug = "" } = useParams();
  const { data: a, error, loading } = useLoad(() => loadAnalysis(year, slug), `${year}/${slug}`);

  if (loading) return <p className="section muted">Loading telemetry…</p>;
  if (error || !a)
    return (
      <div className="section">
        <p className="error">{error ?? "Not found"}</p>
        <Link to="/">← All circuits</Link>
      </div>
    );
  return <Dashboard a={a} />;
}

function Dashboard({ a }: { a: Analysis }) {
  const proj = useMemo(() => makeProjection(a.geometry.center, a.geometry.rotation_deg), [a]);
  const [cursor, setCursor] = useState<number | null>(null);
  const gap = a.simulated.lap_time - a.reference.lap_time;
  const tr = a.traces;

  return (
    <div className="section">
      <Link to="/" className="muted small">
        ← All circuits
      </Link>
      <header className="track-head">
        <p className="eyebrow">
          Round {a.track.round} · {a.track.year} qualifying · {a.track.locality}, {a.track.country}
        </p>
        <h1>{a.track.event_name}</h1>
        <p className="muted">
          {a.track.circuit} · {km(a.geometry.length_m)} · {a.corners.length} turns
        </p>
      </header>

      <div className="stat-row">
        <div className="stat" style={{ borderTopColor: HUMAN }}>
          <span className="stat-label">
            <span className="swatch" style={{ background: a.reference.team_color }} />
            Fastest lap · {a.reference.driver_name}
          </span>
          <span className="stat-value">{lapTime(a.reference.lap_time)}</span>
          <span className="muted small">{a.reference.team}</span>
        </div>
        <div className="stat" style={{ borderTopColor: MACHINE }}>
          <span className="stat-label">The Machine · simulated perfect lap</span>
          <span className="stat-value accent">{lapTime(a.simulated.lap_time)}</span>
          <span className="muted small">{delta(gap)} vs the real lap</span>
        </div>
        <SectorTable a={a} />
      </div>

      <h2 className="block-title">Ghost replay</h2>
      <p className="muted block-lede">Both laps, side by side, in real time. Hover the charts below to find any point on the map.</p>
      <div className="panel">
        <GhostReplay a={a} proj={proj} cursor={cursor} />
      </div>

      <div className="chart-stack">
        <div className="panel">
          <h3 className="panel-title">Speed</h3>
          <LineChart
            x={tr.distance_m}
            series={[
              { values: tr.human_speed_kmh, color: HUMAN, label: a.reference.driver },
              { values: tr.ai_speed_kmh, color: MACHINE, label: "Machine" },
            ]}
            yLabel="km/h"
            cursor={cursor}
            onCursor={setCursor}
          />
        </div>
        <div className="panel">
          <h3 className="panel-title">Time gap</h3>
          <LineChart
            x={tr.distance_m}
            series={[{ values: tr.delta_s, color: MACHINE, label: "Machine vs driver (s)" }]}
            yLabel="seconds"
            zeroLine
            formatValue={(v) => delta(v)}
            cursor={cursor}
            onCursor={setCursor}
          />
          <p className="muted small">Below zero: the machine is ahead.</p>
        </div>
      </div>

      <h2 className="block-title">Inside the simulator</h2>
      <p className="muted block-lede">How the perfect lap is built, step by step, on this track.</p>
      <div className="panel">
        <SimulatorExplainer a={a} proj={proj} />
      </div>

      <div className="chart-grid">
        <div className="panel">
          <h3 className="panel-title">Where the time is</h3>
          <ul className="gains">
            {a.corner_gains.slice(0, 6).map((g) => (
              <li key={g.label}>
                <span className="gain-label">{g.label}</span>
                <span className="gain-bar">
                  <span
                    style={{
                      width: `${Math.min(100, (Math.abs(g.gain_s) / Math.abs(a.corner_gains[0].gain_s || 1)) * 100)}%`,
                      background: g.gain_s < 0 ? MACHINE : HUMAN,
                    }}
                  />
                </span>
                <span className="gain-value">{delta(g.gain_s)}</span>
              </li>
            ))}
          </ul>
          <p className="muted small">Time the machine gains (−) in the 100 m around each corner.</p>
        </div>
        <div className="panel">
          <h3 className="panel-title">The car</h3>
          <dl className="car-spec">
            <div>
              <dt>Tyre grip μ</dt>
              <dd>{a.report.car.grip}</dd>
            </div>
            <div>
              <dt>Downforce ClA</dt>
              <dd>{a.report.car.downforce_cla} m²</dd>
            </div>
            <div>
              <dt>Drag CdA</dt>
              <dd>{a.report.car.drag_cda} m²</dd>
            </div>
            <div>
              <dt>Power</dt>
              <dd>{a.report.car.power_kw} kW</dd>
            </div>
            <div>
              <dt>Mass</dt>
              <dd>{a.report.car.mass_kg} kg</dd>
            </div>
            <div>
              <dt>Setup</dt>
              <dd>{a.report.setup.direction}</dd>
            </div>
          </dl>
          <p className="muted small">Calibrated from this lap: drag from its top speed, grip from its lap time.</p>
          <details className="limits">
            <summary className="small">Model limitations</summary>
            <ul className="small muted">
              {a.report.limitations.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </details>
        </div>
      </div>
    </div>
  );
}

function SectorTable({ a }: { a: Analysis }) {
  return (
    <div className="stat">
      <span className="stat-label">Sectors</span>
      <table className="sectors">
        <thead>
          <tr>
            <th />
            <th>S1</th>
            <th>S2</th>
            <th>S3</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td style={{ color: HUMAN }}>{a.reference.driver}</td>
            {a.reference.sectors.map((s, i) => (
              <td key={i}>{s.toFixed(3)}</td>
            ))}
          </tr>
          <tr>
            <td style={{ color: MACHINE }}>AI</td>
            {a.simulated.sectors.map((s, i) => (
              <td key={i} className={s < a.reference.sectors[i] ? "faster" : ""}>
                {s.toFixed(3)}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}
