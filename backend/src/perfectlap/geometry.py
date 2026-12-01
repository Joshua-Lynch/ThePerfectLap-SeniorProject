"""Track geometry built from a lap's position telemetry.

FastF1 reports car X/Y position in decimetres along with the distance travelled.
We resample that onto an evenly spaced distance grid and derive the unit normal at
each point, which gives the track centreline and its left/right edges.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import savgol_filter

DEFAULT_STEP_M = 2.0
DEFAULT_TRACK_WIDTH_M = 12.0

# Curvature smoothing (see path_curvature). Position is sampled about 4 times a second, so
# the gap between real samples grows with speed: ~4 m in a hairpin, ~20 m at 300 km/h.
CURVATURE_WINDOW_S = 0.8  # smooth over about this much time at the car's speed...
CURVATURE_WINDOWS_M = (9, 13, 17, 21, 25, 31, 37, 45, 55, 65, 81)  # ...using these widths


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

    # Keep the last point when it falls on the grid, so data that is already on a 2 m grid
    # (the exported JSON) is reproduced exactly instead of losing a point on every rerun.
    grid = np.arange(distance_raw[0], distance_raw[-1] + step_m * 1e-3, step_m, dtype=float)
    x = np.interp(grid, distance_raw, x_raw)
    y = np.interp(grid, distance_raw, y_raw)

    dx = np.gradient(x, grid)
    dy = np.gradient(y, grid)
    mag = np.hypot(dx, dy) + 1e-9
    tx, ty = dx / mag, dy / mag

    return TrackGeometry(distance=grid, x=x, y=y, nx=-ty, ny=tx, width=width_m)


def path_curvature(
    x: np.ndarray,
    y: np.ndarray,
    speed_ms: np.ndarray | None = None,
    window_s: float = CURVATURE_WINDOW_S,
) -> np.ndarray:
    """Signed curvature (1/m) at each point of a measured path; positive turning left.

    kappa = (x'y'' - y'x'') / (x'^2 + y'^2)^1.5 needs second derivatives of position, which
    are very sensitive to measurement noise. Two steps keep it usable:

    1. Re-space by arc length. Points on the telemetry distance grid are spaced unevenly
       along the real path (one 2 m step covers anywhere from ~1 to ~3 m), and the
       derivative filter would read that bunching as turning.
    2. Smooth in proportion to speed. Real position samples are ~0.25 s apart, so they sit
       close together in a hairpin and far apart on a fast straight. Each point uses the
       Savitzky-Golay window closest to `window_s` seconds at the local speed: narrow
       enough to keep a hairpin's tight radius, wide enough to keep a straight straight.
    Without `speed_ms`, a fixed ~30 m window is used everywhere.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    seg = np.hypot(np.diff(x), np.diff(y))
    arc = np.concatenate([[0.0], np.cumsum(seg)])
    moved = np.concatenate([[True], seg > 1e-6])  # drop repeated positions
    u = np.arange(0.0, arc[-1], 1.0)  # 1 m spacing along the real path
    xu = np.interp(u, arc[moved], x[moved])
    yu = np.interp(u, arc[moved], y[moved])

    max_window = len(u) - (1 - len(u) % 2)
    windows = [w for w in CURVATURE_WINDOWS_M if w <= max_window] or [max(5, max_window)]
    curvatures = []
    for w in windows:
        dx, dy = savgol_filter(xu, w, 3, deriv=1), savgol_filter(yu, w, 3, deriv=1)
        ddx, ddy = savgol_filter(xu, w, 3, deriv=2), savgol_filter(yu, w, 3, deriv=2)
        curvatures.append((dx * ddy - dy * ddx) / (np.hypot(dx, dy) ** 3 + 1e-12))
    curvatures = np.array(curvatures)

    if speed_ms is None:
        wanted = np.full(len(u), 30.0)
    else:
        wanted = np.interp(u, arc, np.asarray(speed_ms, dtype=float)) * window_s
    pick = np.searchsorted(np.asarray(windows), wanted).clip(0, len(windows) - 1)
    k_u = curvatures[pick, np.arange(len(u))]
    return np.interp(arc, u, k_u)


def nearest_index(grid: np.ndarray, value: float) -> int:
    """Index of the grid point closest to `value`, clamped to the grid."""
    idx = int(np.argmin(np.abs(np.asarray(grid) - value)))
    return max(0, min(len(grid) - 1, idx))
