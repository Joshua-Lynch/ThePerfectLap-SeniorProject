"""Compare a reference lap with a simulated lap and package the result for the API."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import ReferenceLap
from .geometry import TrackGeometry, build_geometry, nearest_index
from .laptime import cumulative_time, sector_times
from .simulation import DEFAULT_CORRIDOR_M, SimulatedLap, perfect_lap

KMH_PER_MS = 3.6
SNAPSHOT_STRIDE = 5  # optimiser snapshots keep every 5th point (10 m); plenty for a smooth line

CORNER_WINDOW_M = 50.0
TOP_CORNERS = 3


@dataclass
class CornerGain:
    label: str
    gain_s: float  # negative = simulated lap faster through this corner
    start_m: float
    end_m: float


def _on_grid(grid: np.ndarray, ref: ReferenceLap, column: str) -> np.ndarray:
    tel = ref.telemetry
    return np.interp(grid, tel["Distance"].to_numpy(), tel[column].astype(float).to_numpy())


def corner_gains(
    ref: ReferenceLap, distance: np.ndarray, delta: np.ndarray, window_m: float = CORNER_WINDOW_M
) -> list[CornerGain]:
    """Time gained or lost in a window around every corner, biggest gain first."""
    gains: list[CornerGain] = []
    for corner in ref.corners:
        mask = (distance >= corner.distance - window_m) & (distance <= corner.distance + window_m)
        idx = np.flatnonzero(mask)
        if len(idx) < 2:
            continue
        gains.append(
            CornerGain(
                label=corner.label,
                gain_s=float(delta[idx[-1]] - delta[idx[0]]),
                start_m=float(distance[idx[0]]),
                end_m=float(distance[idx[-1]]),
            )
        )
    return sorted(gains, key=lambda g: g.gain_s)


def _r(arr: np.ndarray, digits: int = 2) -> list[float]:
    return np.round(np.asarray(arr, dtype=float), digits).tolist()


def build_report(
    ref: ReferenceLap,
    ai_lap_time: float,
    top: list[CornerGain],
    full_throttle_pct: float,
    mean_speed_kmh: float,
    sim: SimulatedLap,
) -> dict:
    delta = ai_lap_time - ref.lap_time
    low_drag = mean_speed_kmh > 225 and full_throttle_pct > 65
    return {
        "headline": (
            f"The simulated lap is {abs(delta):.3f}s {'faster' if delta < 0 else 'slower'} "
            f"than {ref.driver_name}'s {ref.lap_time:.3f}s."
        ),
        "setup": {
            "direction": "Low drag / high top speed" if low_drag else "High downforce",
            "reason": (
                f"{full_throttle_pct:.0f}% of the lap is at full throttle and the average "
                f"speed is {mean_speed_kmh:.0f} km/h."
            ),
        },
        "corners": [
            {"label": g.label, "gain_s": round(abs(g.gain_s), 3)} for g in top if g.gain_s < 0
        ],
        "model": {"name": sim.model, "description": sim.description},
        "car": {
            "grip": round(sim.car.mu, 2),
            "downforce_cla": round(sim.car.cla, 2),
            "drag_cda": round(sim.car.cda, 2),
            "power_kw": round(sim.car.power_w / 1000),
            "mass_kg": round(sim.car.mass_kg),
        },
        "limitations": [
            "The car is a point mass: no weight transfer, suspension or tyre slip angles.",
            "Grip is one calibrated value: no tyre wear, temperature or track evolution.",
            "Power is constant; real ERS deployment varies around the lap.",
            "F1 position data is snapped to a shared reference line and has no track edges, "
            f"so the racing line may only move ±{sim.corridor_m:g} m from it.",
        ],
    }


def analyse(ref: ReferenceLap, corridor_m: float = DEFAULT_CORRIDOR_M) -> dict:
    """Run the simulation for a reference lap and return a JSON-ready dict."""
    tel = ref.telemetry
    geom: TrackGeometry = build_geometry(tel["Distance"], tel["X"], tel["Y"])
    grid = geom.distance

    human_kmh = np.clip(_on_grid(grid, ref, "Speed"), 10.0, None)
    throttle = _on_grid(grid, ref, "Throttle")
    brake = _on_grid(grid, ref, "Brake")
    gear = np.rint(_on_grid(grid, ref, "nGear"))

    sim = perfect_lap(geom, human_kmh / KMH_PER_MS, ref.lap_time, corridor_m)
    ai_time = sim.lap_time

    # Time at every point. Integrating the telemetry speed lands close to, but not exactly
    # on, the official lap time, so stretch each curve to end on its lap time.
    human_cum = cumulative_time(grid, human_kmh / KMH_PER_MS)
    human_cum *= ref.lap_time / human_cum[-1]
    ai_cum = sim.qss.cumulative_time()
    ai_cum *= ai_time / ai_cum[-1]
    delta = ai_cum - human_cum

    gains = corner_gains(ref, grid, delta)
    top = gains[:TOP_CORNERS]

    left_x, left_y, right_x, right_y = geom.edges()
    full_throttle_pct = float(np.mean(throttle >= 98) * 100)

    return {
        "track": ref.track.to_dict(),
        "reference": {
            "driver": ref.driver,
            "driver_name": ref.driver_name,
            "team": ref.team,
            "team_color": f"#{ref.team_color}",
            "lap_time": round(ref.lap_time, 3),
            "sectors": [round(s, 3) for s in ref.sectors],
        },
        "simulated": {
            "model": sim.model,
            "description": sim.description,
            "lap_time": round(ai_time, 3),
            "sectors": [round(s, 3) for s in sector_times(grid, ai_cum, ref.sector_boundaries_m)],
            "corridor_m": sim.corridor_m,
        },
        "optimizer": {
            "reference_line_lap_time": round(sim.optimization.reference_lap_time, 3),
            "history": _r(sim.optimization.history, 3),
            "snapshot_stride": SNAPSHOT_STRIDE,
            "snapshots": [
                {"generation": gen, "lap_time": round(t, 3), "offsets": _r(o[::SNAPSHOT_STRIDE], 2)}
                for gen, t, o in sim.optimization.snapshots
            ],
        },
        "geometry": {
            "length_m": round(geom.length, 1),
            "width_m": geom.width,
            "rotation_deg": ref.rotation_deg,
            "sector_boundaries_m": [round(b, 1) for b in ref.sector_boundaries_m],
            "center": {"x": _r(geom.x, 1), "y": _r(geom.y, 1)},
            "left": {"x": _r(left_x, 1), "y": _r(left_y, 1)},
            "right": {"x": _r(right_x, 1), "y": _r(right_y, 1)},
            "normal": {"x": _r(geom.nx, 4), "y": _r(geom.ny, 4)},
            "ai_line": {"x": _r(sim.x, 2), "y": _r(sim.y, 2)},
            "ai_offsets": _r(sim.offsets, 2),
        },
        "corners": [
            {
                "label": c.label,
                "distance_m": round(c.distance, 1),
                "x": round(float(geom.x[nearest_index(grid, c.distance)]), 1),
                "y": round(float(geom.y[nearest_index(grid, c.distance)]), 1),
            }
            for c in ref.corners
        ],
        "traces": {
            "distance_m": _r(grid, 1),
            "human_speed_kmh": _r(human_kmh, 1),
            "ai_speed_kmh": _r(sim.speed_ms * KMH_PER_MS, 1),
            "ai_corner_limit_kmh": _r(sim.qss.v_corner * KMH_PER_MS, 1),
            "ai_accel_kmh": _r(sim.qss.v_accel * KMH_PER_MS, 1),
            "ai_brake_kmh": _r(sim.qss.v_brake * KMH_PER_MS, 1),
            "human_time_s": _r(human_cum, 3),
            "ai_time_s": _r(ai_cum, 3),
            "delta_s": _r(delta, 3),
            "throttle_pct": _r(throttle, 0),
            "brake": _r(brake, 2),
            "gear": _r(gear, 0),
        },
        "corner_gains": [
            {
                "label": g.label,
                "gain_s": round(g.gain_s, 3),
                "start_m": round(g.start_m, 1),
                "end_m": round(g.end_m, 1),
            }
            for g in gains
        ],
        "report": build_report(ref, ai_time, top, full_throttle_pct, float(human_kmh.mean()), sim),
    }
