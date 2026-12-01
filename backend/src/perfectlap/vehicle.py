"""The car the machine drives: a point mass with tyre grip, downforce, drag and engine power.

All accelerations are in m/s^2 and speeds in m/s, per kilogram of car.

Downforce presses the tyres into the track, so the load on them grows with v^2:

    load(v)     = g + lift_k * v^2                normal force per kg

and every tyre limit is a friction coefficient times that load:

    cornering   = mu_lat   * load(v)
    braking     = mu_brake * load(v)              aerodynamic drag slows the car on top
    traction    = mu_drive * load(v)              rear tyres putting the power down
    engine      = power_per_kg / v
    drag        = drag_k * v^2

The tyres share their grip between cornering and braking or accelerating (friction
ellipse): (a_long / long_limit)^2 + (a_lat / lat_limit)^2 <= 1.

`fit_car` estimates these numbers from the reference lap itself, so the machine drives the
same car with the same setup as the human.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import lsq_linear
from scipy.signal import argrelmin, savgol_filter

from .laptime import cumulative_time

G = 9.81  # m/s^2
KMH_PER_MS = 3.6
REPORT_MASS_KG = 800.0  # car + driver + qualifying fuel, only used to quote power in kW

# Downforce per unit of drag. A 2023 F1 car makes roughly 3-4.5 times as much downforce
# as drag; tying the two together lets a single fitted drag figure set each track's
# downforce level (Monaco high, Monza and thin-air Mexico low).
LIFT_TO_DRAG = 3.5

# Typical values, used when a lap has too little data of some kind to fit from.
DEFAULT_POWER_PER_KG = 650.0
DEFAULT_DRAG_K = 8e-4
DEFAULT_MU_LAT = 1.8
DEFAULT_MU_BRAKE = 1.8
DEFAULT_MU_DRIVE = 1.0

# Plausible ranges for 2023 F1 cars. A fit outside them means noisy data, not a new car.
POWER_PER_KG_RANGE = (450.0, 1000.0)
DRAG_K_RANGE = (3e-4, 1.5e-3)
MU_LAT_RANGE = (1.2, 2.6)
MU_BRAKE_RANGE = (1.2, 3.0)
MU_DRIVE_MIN = 0.6


@dataclass(frozen=True)
class CarParams:
    mu_lat: float  # cornering grip coefficient
    mu_brake: float  # braking grip coefficient
    mu_drive: float  # traction grip coefficient
    lift_k: float  # downforce per kg per (m/s)^2, 1/m
    drag_k: float  # drag deceleration per (m/s)^2, 1/m
    power_per_kg: float  # engine + ERS power at the wheels, W/kg

    # --- limits ---------------------------------------------------------------------------

    def load(self, v):
        return G + self.lift_k * np.square(v)

    def lateral(self, v):
        return self.mu_lat * self.load(v)

    def braking(self, v):
        """Tyre braking capacity, without the help from drag."""
        return self.mu_brake * self.load(v)

    def traction(self, v):
        return self.mu_drive * self.load(v)

    def engine(self, v):
        return self.power_per_kg / np.maximum(v, 1.0)

    def drag(self, v):
        return self.drag_k * np.square(v)

    @property
    def top_speed(self) -> float:
        """Speed (m/s) where all the engine's power goes into beating drag: P/m = k v^3."""
        return float(np.cbrt(self.power_per_kg / self.drag_k))

    def corner_speed(self, curvature) -> np.ndarray:
        """Highest speed the grip allows on a path of this curvature, with no braking or drive.

        v^2 |k| = mu_lat (g + lift_k v^2)  =>  v = sqrt(mu_lat g / (|k| - mu_lat lift_k)).
        When |k| <= mu_lat lift_k, downforce grows faster than the corner demands and grip
        never runs out, so the limit is the car's top speed.
        """
        k = np.abs(np.asarray(curvature, dtype=float))
        top = self.top_speed
        v = np.full(k.shape, top)
        b = self.mu_lat * self.lift_k
        tight = k > b
        v[tight] = np.sqrt(self.mu_lat * G / (k[tight] - b))
        return np.minimum(v, top)

    def curvature_for_speed(self, v) -> np.ndarray:
        """The curvature whose corner speed is exactly `v` (inverse of `corner_speed`)."""
        v = np.maximum(np.asarray(v, dtype=float), 1.0)
        return self.lateral(v) / np.square(v)

    # --- reporting ------------------------------------------------------------------------

    def summary(self) -> dict:
        """Readable numbers for the report (g at typical speeds, kW for an ~800 kg car)."""
        slow, fast = 100 / KMH_PER_MS, 250 / KMH_PER_MS
        return {
            "cornering_g_100kmh": round(float(self.lateral(slow)) / G, 2),
            "cornering_g_250kmh": round(float(self.lateral(fast)) / G, 2),
            "braking_g_100kmh": round(float(self.braking(slow) + self.drag(slow)) / G, 2),
            "braking_g_250kmh": round(float(self.braking(fast) + self.drag(fast)) / G, 2),
            "traction_g_100kmh": round(float(self.traction(slow)) / G, 2),
            "power_kw": round(self.power_per_kg * REPORT_MASS_KG / 1000, 0),
            "top_speed_kmh": round(self.top_speed * KMH_PER_MS, 1),
        }

    def to_dict(self) -> dict:
        return {k: float(v) for k, v in asdict(self).items()}


# --- fitting the car to a lap ----------------------------------------------------------------


def longitudinal_accel(distance: np.ndarray, speed_ms: np.ndarray, window_s: float = 0.6):
    """Acceleration (m/s^2) along the track at each point, from the speed trace.

    Speed is differentiated against time (not distance) and smoothed over `window_s`, which
    matches how the telemetry was sampled (a few times a second).
    """
    dt = 0.05
    t = cumulative_time(distance, speed_ms)
    tt = np.arange(0.0, t[-1], dt)
    vt = np.interp(tt, t, speed_ms)
    window = max(5, int(round(window_s / dt)) | 1)
    window = min(window, len(vt) - (1 - len(vt) % 2))
    at = savgol_filter(vt, window, 2, deriv=1, delta=dt)
    return np.interp(t, tt, at)


def _binned_median(v, values, mask, edges, min_points):
    centres, medians, counts = [], [], []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = mask & (v >= lo) & (v < hi)
        if m.sum() >= min_points:
            centres.append(np.median(v[m]))
            medians.append(np.median(values[m]))
            counts.append(m.sum())
    return np.array(centres), np.array(medians), np.array(counts)


def _fit_engine_and_drag(v, accel, mask) -> tuple[float, float]:
    """Fit a = P/m / v - drag_k v^2 to full-throttle running on straights."""
    edges = np.arange(150, 361, 10) / KMH_PER_MS
    vs, med, n = _binned_median(v, accel, mask, edges, min_points=10)
    if len(vs) < 3:
        power, drag_k = DEFAULT_POWER_PER_KG, DEFAULT_DRAG_K
    else:
        w = np.sqrt(n)
        design = np.column_stack([1.0 / vs, -np.square(vs)]) * w[:, None]
        lo = (POWER_PER_KG_RANGE[0], DRAG_K_RANGE[0])
        hi = (POWER_PER_KG_RANGE[1], DRAG_K_RANGE[1])
        power, drag_k = lsq_linear(design, med * w, bounds=(lo, hi)).x
    # The reference car reached its top speed, so the fitted car must be able to as well.
    v_needed = 1.01 * float(np.max(v))
    if np.cbrt(power / drag_k) < v_needed:
        drag_k = power / v_needed**3
    return float(power), float(drag_k)


def _corner_indices(distance, speed, corner_distances, half_window_m=50.0):
    """Index ranges around every corner: FastF1's corner list, else the speed minima."""
    if len(corner_distances) >= 3:
        centres = [int(np.argmin(np.abs(distance - c))) for c in corner_distances]
    else:
        step = float(np.mean(np.diff(distance)))
        centres = list(argrelmin(speed, order=max(1, int(half_window_m / step)))[0])
    half = max(1, int(round(half_window_m / float(np.mean(np.diff(distance))))))
    return [(max(0, c - half), min(len(distance), c + half + 1)) for c in centres]


def fit_car(
    distance: np.ndarray,
    speed_ms: np.ndarray,
    curvature: np.ndarray,
    throttle: np.ndarray,
    brake: np.ndarray,
    corner_distances: Sequence[float] = (),
) -> CarParams:
    """Estimate the car's limits from one lap of telemetry.

    1. Engine and drag: on full throttle on the straights, a = P/m / v - drag_k v^2. Fitted
       to the median acceleration in each 10 km/h band, so DRS and tows average out.
    2. Downforce: LIFT_TO_DRAG times the fitted drag.
    3. Cornering grip: at each corner, the peak lateral acceleration v^2 |k| divided by the
       tyre load there; the median over the lap's corners.
    4. Braking grip: the deceleration in straight-line braking (minus drag) divided by the
       tyre load; the 90th percentile, i.e. what the car does under full braking.
    5. Traction: the same for full-throttle acceleration below 160 km/h, where the rear
       tyres rather than the engine limit the car.

    Every value is kept within a plausible range for a 2023 F1 car (see *_RANGE above).
    """
    d = np.asarray(distance, dtype=float)
    v = np.asarray(speed_ms, dtype=float)
    k = np.abs(np.asarray(curvature, dtype=float))
    throttle = np.asarray(throttle, dtype=float)
    brake = np.asarray(brake, dtype=float)
    accel = longitudinal_accel(d, v)

    flat_out = throttle >= 99
    straight = k < 1 / 500
    power, drag_k = _fit_engine_and_drag(v, accel, flat_out & straight & (v > 150 / KMH_PER_MS))
    lift_k = LIFT_TO_DRAG * drag_k
    load = G + lift_k * np.square(v)

    lateral = np.square(v) * k
    peaks = []
    for lo, hi in _corner_indices(d, v, corner_distances):
        j = lo + int(np.argmax(lateral[lo:hi]))
        peaks.append(lateral[j] / load[j])
    mu_lat = float(np.median(peaks)) if len(peaks) >= 3 else DEFAULT_MU_LAT

    braking = (brake > 0.5) & (k < 1 / 300) & (v > 20)
    if braking.sum() >= 10:
        tyre_decel = -accel[braking] - drag_k * np.square(v[braking])
        mu_brake = float(np.percentile(tyre_decel / load[braking], 90))
    else:
        mu_brake = DEFAULT_MU_BRAKE

    launching = flat_out & (v > 15) & (v < 160 / KMH_PER_MS)
    if launching.sum() >= 10:
        drive = accel[launching] + drag_k * np.square(v[launching])
        mu_drive = float(np.percentile(drive / load[launching], 90))
    else:
        mu_drive = DEFAULT_MU_DRIVE

    mu_brake = float(np.clip(mu_brake, *MU_BRAKE_RANGE))
    return CarParams(
        mu_lat=float(np.clip(mu_lat, *MU_LAT_RANGE)),
        mu_brake=mu_brake,
        mu_drive=float(np.clip(mu_drive, MU_DRIVE_MIN, mu_brake)),
        lift_k=lift_k,
        drag_k=drag_k,
        power_per_kg=power,
    )
