import { useEffect, useMemo, useState } from "react";
import { ACCEL, BRAKE, CORNER, HUMAN, MACHINE, RAMP_CSS, bucketedColors } from "../lib/colors";
import { searchSorted, type Projection } from "../lib/geometry";
import { delta, lapTime } from "../format";
import type { Analysis, XY } from "../types";
import { LineChart, type Band, type Series } from "./LineChart";
import { TrackMap } from "./TrackMap";

interface Props {
  a: Analysis;
  proj: Projection;
}

type StepKey = "corner" | "accel" | "brake" | "combine" | "line";

const STEPS: { key: StepKey; title: string }[] = [
  { key: "corner", title: "Cornering limit" },
  { key: "accel", title: "Acceleration pass" },
  { key: "brake", title: "Braking pass" },
  { key: "combine", title: "The perfect lap" },
  { key: "line", title: "Racing-line search" },
];

const SWEEP_MS = 4500;
const EXAGGERATION = 25;
const SPEED_CAP_KMH = 380; // the cornering limit is "unlimited" on straights; cap it for display

/** A step-by-step, animated walkthrough of how the simulated lap is built. */
export function SimulatorExplainer({ a, proj }: Props) {
  const [step, setStep] = useState(0);
  const [progress, setProgress] = useState(1);
  const [cursor, setCursor] = useState<number | null>(null);
  const key = STEPS[step].key;
  const tr = a.traces;
  const x = tr.distance_m;
  const n = x.length;
  const L = x[n - 1];

  // Every step animates from 0 to 1 when it is opened (or replayed).
  const [runId, setRunId] = useState(0);
  useEffect(() => {
    setProgress(0);
    const start = performance.now();
    const duration = key === "line" ? 6000 : key === "accel" || key === "brake" ? SWEEP_MS : 1200;
    let frame = requestAnimationFrame(function tick(now) {
      const p = Math.min((now - start) / duration, 1);
      setProgress(easeInOut(p));
      if (p < 1) frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [key, runId]);

  const cornerLimit = useMemo(() => tr.ai_corner_limit_kmh.map((v) => Math.min(v, SPEED_CAP_KMH)), [tr]);
  const cornerColors = useMemo(() => bucketedColors(cornerLimit, Math.min(...cornerLimit), SPEED_CAP_KMH), [cornerLimit]);
  const yDomain: [number, number] = [0, SPEED_CAP_KMH + 10];

  // Which limit is in charge at each point, as coloured bands for the final step.
  const bands = useMemo<Band[]>(() => {
    const out: Band[] = [];
    let cur = "";
    let from = 0;
    for (let i = 0; i < n; i++) {
      const m =
        tr.ai_brake_kmh[i] < tr.ai_accel_kmh[i] - 0.5 ? BRAKE : tr.ai_speed_kmh[i] >= tr.ai_corner_limit_kmh[i] - 1 ? CORNER : ACCEL;
      if (m !== cur) {
        if (cur) out.push({ from: x[from], to: x[i], color: cur + "22" });
        cur = m;
        from = i;
      }
    }
    out.push({ from: x[from], to: L, color: cur + "22" });
    return out;
  }, [tr, x, n, L]);

  let series: Series[] = [];
  let sweep: { from: number; to: number; color: string } | null = null;
  let mapColors: string[] | undefined;
  let lines: { xy: XY; color: string; width?: number; dashed?: boolean; opacity?: number }[] = [];
  let showBands = false;
  const faint = 0.35;

  if (key === "corner") {
    series = [{ values: cornerLimit, color: CORNER, label: "Cornering limit", reveal: [0, L * progress] }];
    mapColors = cornerColors;
  } else if (key === "accel") {
    const to = L * progress;
    series = [
      { values: cornerLimit, color: CORNER, label: "Cornering limit", opacity: faint, width: 1.5 },
      { values: tr.ai_accel_kmh, color: ACCEL, label: "Acceleration pass", reveal: [0, to], width: 2.5 },
    ];
    sweep = { from: 0, to: searchSorted(x, to), color: ACCEL };
  } else if (key === "brake") {
    const from = L * (1 - progress);
    series = [
      { values: cornerLimit, color: CORNER, label: "Cornering limit", opacity: faint, width: 1.5 },
      { values: tr.ai_accel_kmh, color: ACCEL, label: "Acceleration pass", opacity: faint, width: 1.5 },
      { values: tr.ai_brake_kmh, color: BRAKE, label: "Braking pass", reveal: [from, L], width: 2.5 },
    ];
    sweep = { from: searchSorted(x, from), to: n - 1, color: BRAKE };
  } else if (key === "combine") {
    series = [
      { values: cornerLimit, color: CORNER, label: "Cornering", opacity: faint, width: 1 },
      { values: tr.ai_accel_kmh, color: ACCEL, label: "Acceleration", opacity: faint, width: 1 },
      { values: tr.ai_brake_kmh, color: BRAKE, label: "Braking", opacity: faint, width: 1 },
      { values: tr.human_speed_kmh, color: HUMAN, label: a.reference.driver, width: 1.5, opacity: 0.8 },
      { values: tr.ai_speed_kmh, color: MACHINE, label: "Perfect lap", width: 2.5, reveal: [0, L * progress] },
    ];
    showBands = true;
    mapColors = bucketedColors(tr.ai_speed_kmh, Math.min(...tr.ai_speed_kmh), Math.max(...tr.ai_speed_kmh));
  }

  return (
    <div className="explainer">
      <ol className="steps" role="tablist">
        {STEPS.map((s, i) => (
          <li key={s.key}>
            <button role="tab" aria-selected={i === step} className={i === step ? "active" : i < step ? "done" : ""} onClick={() => setStep(i)}>
              <span className="step-num">{i + 1}</span>
              {s.title}
            </button>
          </li>
        ))}
      </ol>

      <div className="explainer-body">
        <div className="explainer-text">
          <StepText step={key} a={a} />
          <div className="explainer-nav">
            <button className="ghost-btn" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>
              ← Back
            </button>
            <button className="ghost-btn" onClick={() => setRunId((r) => r + 1)}>
              ↻ Replay
            </button>
            <button className="button" onClick={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))} disabled={step === STEPS.length - 1}>
              Next →
            </button>
          </div>
        </div>

        {key === "line" ? (
          <LineSearch a={a} proj={proj} progress={progress} />
        ) : (
          <div className="explainer-visual">
            <div className="explainer-map">
              <TrackMap a={a} proj={proj} colors={mapColors} lines={lines} sweep={sweep} cursor={cursor} showCorners={false} className="map-svg" />
              {mapColors && (
                <div className="map-legend">
                  <span className="muted small">slow</span>
                  <span className="ramp" style={{ background: RAMP_CSS }} />
                  <span className="muted small">fast</span>
                </div>
              )}
            </div>
            <LineChart
              x={x}
              series={series}
              yLabel="Speed (km/h)"
              yDomain={yDomain}
              bands={showBands ? bands : undefined}
              onCursor={setCursor}
              height={240}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function StepText({ step, a }: { step: StepKey; a: Analysis }) {
  const car = a.report.car;
  switch (step) {
    case "corner":
      return (
        <>
          <h3>How fast can each corner be taken?</h3>
          <p>
            In a corner the tyres must push the car sideways. The tighter the corner, the more
            grip that takes. Grip comes from the tyres (<b>μ = {car.grip}</b>) plus downforce,
            which grows with the square of speed, so faster corners get extra grip.
          </p>
          <p className="formula">v² · k ≤ μ · (g + ½ρ·ClA·v² / m)</p>
          <p className="muted small">
            Solving for v gives a speed ceiling at every point. On straights there is no ceiling.
            The map is coloured by it: blue is a tight, slow corner.
          </p>
        </>
      );
    case "accel":
      return (
        <>
          <h3>Accelerate out of every corner</h3>
          <p>
            Driving forwards, the car accelerates as hard as it can: limited by engine power (
            <b>{car.power_kw} kW</b>), by rear-tyre traction, and by drag (<b>CdA {car.drag_cda}</b>
            ), which is why the curve flattens at top speed.
          </p>
          <p className="muted small">Whenever it hits a corner's ceiling it has to drop to it, then accelerates again.</p>
        </>
      );
    case "brake":
      return (
        <>
          <h3>Brake into every corner</h3>
          <p>
            The acceleration pass arrives at corners far too fast. So the simulator also works
            <b> backwards</b> from each corner, braking as hard as the grip allows. That shows
            the latest possible braking point that still makes the corner.
          </p>
          <p className="muted small">Drag helps here: at high speed the air slows the car as much as the brakes.</p>
        </>
      );
    case "combine":
      return (
        <>
          <h3>The perfect lap is the lowest of the three</h3>
          <p>
            At every point the car can go no faster than any of the limits, so the perfect lap is
            their minimum. The background shows which limit is in charge:{" "}
            <span style={{ color: BRAKE }}>braking</span>, <span style={{ color: ACCEL }}>acceleration</span> or{" "}
            <span style={{ color: CORNER }}>cornering</span>.
          </p>
          <p className="muted small">
            The car's grip was calibrated so that, on the real line, this method reproduces{" "}
            {a.reference.driver_name}'s {lapTime(a.reference.lap_time)} exactly. Any time gained is from the racing
            line and from driving at the limit everywhere.
          </p>
        </>
      );
    case "line":
      return (
        <>
          <h3>Search for a faster racing line</h3>
          <p>
            A genetic algorithm breeds racing lines. Each line is driven with the method above,
            the fastest ones become parents of the next generation, and small random mutations
            keep it exploring.
          </p>
          <p className="muted small">
            The line may move up to ±{a.simulated.corridor_m} m from the reference line. On the map,
            sideways moves are exaggerated {EXAGGERATION}× so you can see them.
          </p>
        </>
      );
  }
}

function LineSearch({ a, proj, progress }: { a: Analysis; proj: Projection; progress: number }) {
  const opt = a.optimizer;
  const snaps = opt.snapshots;
  const idx = Math.min(snaps.length - 1, Math.floor(progress * snaps.length));
  const snap = snaps[idx];
  const n = a.traces.distance_m.length;

  const offsets = useMemo(() => expand(snap.offsets, opt.snapshot_stride, n), [snap, opt.snapshot_stride, n]);
  const line = useMemo<XY>(() => {
    const g = a.geometry;
    return {
      x: g.center.x.map((cx, i) => cx + g.normal.x[i] * offsets[i] * EXAGGERATION),
      y: g.center.y.map((cy, i) => cy + g.normal.y[i] * offsets[i] * EXAGGERATION),
    };
  }, [a.geometry, offsets]);

  const gens = opt.history.map((_, i) => i);
  const corridor = a.simulated.corridor_m;
  const gain = snap.lap_time - a.reference.lap_time;

  return (
    <div className="explainer-visual">
      <div className="explainer-map">
        <TrackMap
          a={a}
          proj={proj}
          lines={[
            { xy: a.geometry.center, color: HUMAN, width: 2, opacity: 0.7 },
            { xy: line, color: MACHINE, width: 2.5 },
          ]}
          showCorners={false}
          className="map-svg"
        />
        <div className="gen-badge">
          <span className="muted small">Generation</span>
          <b>{snap.generation}</b>
          <span className="muted small">Lap</span>
          <b className="accent">{lapTime(snap.lap_time)}</b>
          <span className="muted small">vs {a.reference.driver}</span>
          <b>{delta(gain)}</b>
        </div>
      </div>
      <div className="two-charts">
        <LineChart
          x={a.traces.distance_m}
          series={[
            { values: new Array(n).fill(corridor), color: "#8b93a7", label: "Corridor", dashed: true, width: 1 },
            { values: new Array(n).fill(-corridor), color: "#8b93a7", label: " ", dashed: true, width: 1, opacity: 0 },
            { values: offsets, color: MACHINE, label: "Line offset", width: 2 },
          ]}
          yLabel="Offset (m)"
          yDomain={[-corridor * 1.2, corridor * 1.2]}
          zeroLine
          formatValue={(v) => v.toFixed(2)}
          height={170}
        />
        <LineChart
          x={gens}
          xLabel="Generation"
          series={[{ values: opt.history, color: MACHINE, label: "Best lap time (s)", reveal: [0, snap.generation] }]}
          yLabel="Lap time (s)"
          formatValue={(v) => v.toFixed(3)}
          cursor={Math.min(snap.generation, gens.length - 1)}
          height={170}
        />
      </div>
    </div>
  );
}

/** Snapshot offsets keep every `stride`-th point; fill in the rest linearly. */
function expand(values: number[], stride: number, n: number): number[] {
  const out = new Array<number>(n);
  for (let i = 0; i < n; i++) {
    const j = Math.floor(i / stride);
    const f = (i % stride) / stride;
    const a = values[j] ?? values[values.length - 1];
    const b = values[j + 1] ?? values[0];
    out[i] = a + (b - a) * f;
  }
  return out;
}

function easeInOut(p: number) {
  return p < 0.5 ? 2 * p * p : 1 - (-2 * p + 2) ** 2 / 2;
}
