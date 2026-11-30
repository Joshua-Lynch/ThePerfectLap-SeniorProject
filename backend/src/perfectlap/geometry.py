"""Track geometry built from a lap's position telemetry.

FastF1 reports car X/Y position in decimetres along with the distance travelled.
We resample that onto an evenly spaced distance grid and derive the unit normal at
each point, which gives the track centreline and its left/right edges.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

DEFAULT_STEP_M = 2.0
DEFAULT_TRACK_WIDTH_M = 12.0


@dataclass
class TrackGeometry:
    distance: np.ndarray  # metres along the lap, evenly spaced
    x: np.ndarray  # centreline, metres
    y: np.ndarray
    nx: np.ndarray  # unit normal (points to the left of travel)
    ny: np.ndarray
    width: float = DEFAULT_TRACK_WIDTH_M

    @property
    def length(self) -> float:
        return float(self.distance[-1] - self.distance[0])

    def edges(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return (left_x, left_y, right_x, right_y)."""
        half = self.width / 2.0
        return (
            self.x + self.nx * half,
            self.y + self.ny * half,
            self.x - self.nx * half,
            self.y - self.ny * half,
        )


def build_geometry(
    distance_raw: np.ndarray,
    x_raw_dm: np.ndarray,
    y_raw_dm: np.ndarray,
    step_m: float = DEFAULT_STEP_M,
    width_m: float = DEFAULT_TRACK_WIDTH_M,
) -> TrackGeometry:
    """Resample raw telemetry positions onto a uniform distance grid."""
    distance_raw = np.asarray(distance_raw, dtype=float)
    x_raw = np.asarray(x_raw_dm, dtype=float) / 10.0  # decimetres -> metres
    y_raw = np.asarray(y_raw_dm, dtype=float) / 10.0

    grid = np.arange(distance_raw[0], distance_raw[-1], step_m, dtype=float)
    x = np.interp(grid, distance_raw, x_raw)
    y = np.interp(grid, distance_raw, y_raw)

    dx = np.gradient(x, grid)
    dy = np.gradient(y, grid)
    mag = np.hypot(dx, dy) + 1e-9
    tx, ty = dx / mag, dy / mag

    return TrackGeometry(distance=grid, x=x, y=y, nx=-ty, ny=tx, width=width_m)


def nearest_index(grid: np.ndarray, value: float) -> int:
    """Index of the grid point closest to `value`, clamped to the grid."""
    idx = int(np.argmin(np.abs(np.asarray(grid) - value)))
    return max(0, min(len(grid) - 1, idx))
