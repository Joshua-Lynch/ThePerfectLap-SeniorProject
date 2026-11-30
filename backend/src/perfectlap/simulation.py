"""The "machine" side of Man vs Machine: models that produce a simulated lap.

Every model takes the track geometry (plus the reference lap, for models that start from
it) and returns a speed profile and a racing line on the same distance grid. The rest of
the app only depends on `SimulatedLap`, so models can be swapped without touching the API
or the frontend.

Status: only `baseline_model` exists so far. It is the model the original desktop app used
and is NOT a physics simulation: it smooths the human speed trace and scales it up by 5%,
and it follows the human line. The physics-based minimum-time model and the racing-line
optimiser replace it next.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import savgol_filter

from .geometry import TrackGeometry

KMH_PER_MS = 3.6


@dataclass
class SimulatedLap:
    model: str
    description: str
    speed_ms: np.ndarray
    x: np.ndarray  # racing line, metres
    y: np.ndarray


def baseline_model(
    geom: TrackGeometry, human_speed_kmh: np.ndarray, boost: float = 1.05
) -> SimulatedLap:
    """Original placeholder: smoothed human speed x `boost`, on the human line."""
    window = min(51, len(human_speed_kmh) - (1 - len(human_speed_kmh) % 2))
    smoothed = savgol_filter(human_speed_kmh, window, 3) if window > 3 else human_speed_kmh
    ai_kmh = np.clip(smoothed * boost, 10.0, 360.0)
    return SimulatedLap(
        model="baseline",
        description=(
            "Placeholder model: the reference speed trace smoothed and scaled up by "
            f"{(boost - 1) * 100:.0f}%, following the reference line."
        ),
        speed_ms=ai_kmh / KMH_PER_MS,
        x=geom.x.copy(),
        y=geom.y.copy(),
    )
