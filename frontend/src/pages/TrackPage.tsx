import { Link, useParams } from "react-router-dom";
import { TrackOutline } from "../components/TrackOutline";
import { loadAnalysis, useLoad } from "../data";
import { delta, km, lapTime } from "../format";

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

  const gap = a.simulated.lap_time - a.reference.lap_time;

  return (
    <div className="section">
      <Link to="/" className="muted small">
        ← All circuits
      </Link>
      <header className="track-head">
        <div>
          <p className="eyebrow">
            Round {a.track.round} · {a.track.year} · {a.track.locality}, {a.track.country}
          </p>
          <h1>{a.track.event_name}</h1>
          <p className="muted">
            {a.track.circuit} · {km(a.geometry.length_m)} · {a.corners.length} turns
          </p>
        </div>
      </header>

      <div className="stat-row">
        <div className="stat">
          <span className="stat-label">
            <span className="swatch" style={{ background: a.reference.team_color }} />
            {a.reference.driver_name} · {a.reference.team}
          </span>
          <span className="stat-value">{lapTime(a.reference.lap_time)}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Simulated lap</span>
          <span className="stat-value accent">{lapTime(a.simulated.lap_time)}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Gap</span>
          <span className="stat-value">{delta(gap)}</span>
        </div>
      </div>

      <div className="panel">
        <TrackOutline
          className="track-map"
          outline={a.geometry.center}
          rotation={a.geometry.rotation_deg}
          strokeWidth={6}
        />
        <p className="muted small">
          The full analysis dashboard (interactive map, ghost replay, speed and delta traces,
          corner breakdown) is coming next.
        </p>
      </div>

      <p className="note small">Model: {a.simulated.description}</p>
    </div>
  );
}
