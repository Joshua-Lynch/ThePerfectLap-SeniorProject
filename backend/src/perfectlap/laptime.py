"""Lap time from a speed profile.

Between two grid points the car covers ds metres while its speed goes from v0 to v1.
Assuming constant acceleration over that segment, the time taken is

    dt = 2 * ds / (v0 + v1)

Summing dt over the lap (trapezoidal integration) gives the lap time, and the running
sum gives the time at every point, which we use for time-delta plots and ghost replays.
"""

from __future__ import annotations

import numpy as np

MIN_SPEED_MS = 1.0  # avoids dividing by zero if a trace touches 0


def cumulative_time(distance: np.ndarray, speed_ms: np.ndarray) -> np.ndarray:
    """Elapsed time (s) at each grid point, starting at 0."""
    distance = np.asarray(distance, dtype=float)
    v = np.maximum(np.asarray(speed_ms, dtype=float), MIN_SPEED_MS)
    ds = np.diff(distance)
    dt = 2.0 * ds / (v[:-1] + v[1:])
    return np.concatenate([[0.0], np.cumsum(dt)])


def lap_time(distance: np.ndarray, speed_ms: np.ndarray) -> float:
    return float(cumulative_time(distance, speed_ms)[-1])


def sector_times(
    distance: np.ndarray, cum_time: np.ndarray, boundaries_m: tuple[float, float]
) -> list[float]:
    """Split a lap into three sectors at the given distances (end of S1, end of S2)."""
    t1 = float(np.interp(boundaries_m[0], distance, cum_time))
    t2 = float(np.interp(boundaries_m[1], distance, cum_time))
    total = float(cum_time[-1])
    return [t1, t2 - t1, total - t2]
