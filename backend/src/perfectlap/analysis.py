"""Compare a reference lap with a simulated lap and package the result for the API."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import ReferenceLap
from .geometry import TrackGeometry, build_geometry, nearest_index
from .laptime import cumulative_time, sector_times
from .simulation import (
    DEFAULT_MODEL,
    KMH_PER_MS,
    MODELS,
    SimulatedLap,
    baseline_model,
    physics_model,
)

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
        "model": {
            "name": sim.model,
            "description": sim.description,
            "parameters": sim.car.summary() if sim.car is not None else {},
        },
        "limitations": list(sim.limitations),
    }


def analyse(ref: ReferenceLap, model: str = DEFAULT_MODEL) -> dict:
    """Run the simulation for a reference lap and return a JSON-ready dict."""
    if model not in MODELS:
        raise ValueError(f"Unknown model {model!r}; choose from {', '.join(MODELS)}")
    tel = ref.telemetry
    geom: TrackGeometry = build_geometry(tel["Distance"], tel["X"], tel["Y"])
    grid = geom.distance

    human_kmh = np.clip(_on_grid(grid, ref, "Speed"), 10.0, None)
    throttle = _on_grid(grid, ref, "Throttle")
    brake = _on_grid(grid, ref, "Brake")
    gear = np.rint(_on_grid(grid, ref, "nGear"))

    if model == "baseline":
        sim = baseline_model(geom, human_kmh)
    else:
        corner_distances = [c.distance for c in ref.corners]
        sim = physics_model(geom, human_kmh, throttle, brake, corner_distances)

    human_cum = cumulative_time(grid, human_kmh / KMH_PER_MS)
    ai_cum = cumulative_time(grid, sim.speed_ms)

    # Integrating the telemetry speed lands close to, but not exactly on, the official lap
    # time. Scale both curves by the same factor so the human lap matches the timing screen.
    calibration = ref.lap_time / human_cum[-1]
    human_cum *= calibration
    ai_cum *= calibration
    delta = ai_cum - human_cum

    ai_time = float(ai_cum[-1])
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
        },
        "geometry": {
            "length_m": round(geom.length, 1),
            "width_m": geom.width,
            "rotation_deg": ref.rotation_deg,
            "sector_boundaries_m": [round(b, 1) for b in ref.sector_boundaries_m],
            "center": {"x": _r(geom.x, 1), "y": _r(geom.y, 1)},
            "left": {"x": _r(left_x, 1), "y": _r(left_y, 1)},
            "right": {"x": _r(right_x, 1), "y": _r(right_y, 1)},
            "ai_line": {"x": _r(sim.x, 1), "y": _r(sim.y, 1)},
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
