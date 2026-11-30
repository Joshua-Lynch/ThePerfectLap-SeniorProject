import { Link } from "react-router-dom";
import { TrackOutline } from "../components/TrackOutline";
import { loadIndex, useLoad } from "../data";
import { delta, km, lapTime } from "../format";

export function Home() {
  const { data, error, loading } = useLoad(loadIndex, "index");
  const season = data ? String(data.default_season) : "";
  const cards = data?.seasons[season] ?? [];

  return (
    <>
      <section className="hero">
        <p className="eyebrow">Man vs Machine · {season || "…"} qualifying</p>
        <h1>
          How fast could the <span className="accent">perfect lap</span> be?
        </h1>
        <p className="lede">
          Real telemetry from the fastest lap of Formula 1 qualifying, compared with a simulated lap
          that pushes the car to its limits. Pick a circuit to see where the time is.
        </p>
        <a className="button" href="#circuits">
          Pick a circuit
        </a>
      </section>

      <section id="circuits" className="section">
        <div className="section-head">
          <h2>Circuits</h2>
          {cards.length > 0 && <span className="muted">{cards.length} tracks</span>}
        </div>

        {loading && <p className="muted">Loading circuits…</p>}
        {error && <p className="error">{error}</p>}

        <div className="card-grid">
          {cards.map((c) => (
            <Link key={c.slug} to={`/${c.year}/${c.slug}`} className="track-card">
              <div className="track-card-top">
                <span className="round">R{c.round}</span>
                <span className="muted">{c.country}</span>
              </div>
              <TrackOutline className="track-card-outline" outline={c.outline} rotation={c.rotation_deg} />
              <h3>{c.event_name.replace(" Grand Prix", "")}</h3>
              <p className="muted small">
                {c.circuit} · {km(c.length_m)} · {c.corner_count} turns
              </p>
              <dl className="card-stats">
                <div>
                  <dt>
                    <span className="swatch" style={{ background: c.team_color }} />
                    Fastest · {c.driver}
                  </dt>
                  <dd>{lapTime(c.lap_time)}</dd>
                </div>
                <div>
                  <dt>Simulated</dt>
                  <dd className="accent">{delta(c.simulated_lap_time - c.lap_time)}</dd>
                </div>
              </dl>
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
