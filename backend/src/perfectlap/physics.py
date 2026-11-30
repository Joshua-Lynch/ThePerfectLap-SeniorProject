"""Quasi-steady-state lap simulation: the fastest a point-mass car can drive a given line.

The car is modelled as a point mass with aerodynamic downforce and drag, tyre grip that
grows with downforce, and a power limit. For a line through the track we compute three
speed limits at every point:

1. **Cornering limit.** In a corner of curvature k the tyres must supply the centripetal
   acceleration v^2 * k. Grip is mu * (g + downforce/m) and downforce grows with v^2, so

       v^2 * k <= mu * (g + c_L * v^2)   with   c_L = 0.5 * rho * ClA / m

   which gives v_max = sqrt(mu * g / (k - mu * c_L)), or no limit if k <= mu * c_L.

2. **Acceleration pass (forwards).** Starting from each corner the car accelerates as hard
   as the engine (P / (m v)) and the grip left over from cornering (friction circle) allow,
   minus aerodynamic drag. Only the rear tyres drive, so traction is about half the grip.

3. **Braking pass (backwards).** Walking backwards from each corner, the car brakes as hard
   as the remaining grip plus drag allow, so it arrives exactly at the cornering limit.

The lap is the pointwise minimum of the three. A lap is a closed loop, so both passes go
round twice to settle the speed across the start/finish line.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.optimize import brentq

G = 9.81  # m/s^2
RHO = 1.2  # air density, kg/m^3
MAX_SPEED_MS = 110.0  # 396 km/h, a ceiling for display; drag stops the car well before this
CURVATURE_SMOOTHING_M = 12.0
MIN_RADIUS_M = 12.0  # tighter than any F1 hairpin; caps glitches in the position data


@dataclass(frozen=True)
class Car:
    mass_kg: float = 798.0  # 2023 minimum weight including driver
    power_w: float = 700e3  # engine plus ERS at the wheels, roughly 940 hp
    mu: float = 1.7  # tyre friction coefficient
    cla: float = 4.5  # downforce coefficient x frontal area, m^2
    cda: float = 1.2  # drag coefficient x frontal area, m^2
    drive_grip_share: float = 0.5  # only the rear tyres drive the car
    brake_grip_share: float = 0.85  # braking uses most, not all, of the grip

    @property
    def downforce_k(self) -> float:
        return 0.5 * RHO * self.cla / self.mass_kg

    @property
    def drag_k(self) -> float:
        return 0.5 * RHO * self.cda / self.mass_kg

    def to_dict(self) -> dict:
        return {k: round(v, 4) for k, v in asdict(self).items()}


@dataclass
class QssResult:
    v_corner: np.ndarray  # cornering limit (m/s), capped at MAX_SPEED_MS
    v_accel: np.ndarray  # forward pass
    v_brake: np.ndarray  # backward pass
    v: np.ndarray  # final speed = min of the three
    ds: np.ndarray  # segment lengths (m), ds[i] is from point i to i+1 (wrapping)

    @property
    def lap_time(self) -> float:
        v = self.v
        return float(np.sum(2.0 * self.ds / (v + np.roll(v, -1))))

    def cumulative_time(self) -> np.ndarray:
        dt = 2.0 * self.ds[:-1] / (self.v[:-1] + self.v[1:])
        return np.concatenate([[0.0], np.cumsum(dt)])


def segment_lengths(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Length of each segment of a closed line, including the one back to the start."""
    return np.hypot(np.roll(x, -1) - x, np.roll(y, -1) - y)


def curvature(x: np.ndarray, y: np.ndarray, smoothing_m: float = CURVATURE_SMOOTHING_M):
    """Signed curvature (1/m) of a closed line, smoothed over `smoothing_m` metres.

    Positions are noisy, and curvature is a second derivative, so we differentiate the
    heading angle (one derivative), remove single-sample glitches with a median filter,
    smooth the result, and cap it at the tightest corner an F1 car can take.
    """
    ds = segment_lengths(x, y)
    heading = np.unwrap(np.arctan2(np.roll(y, -1) - y, np.roll(x, -1) - x))
    # Remove the 2*pi turn of a closed lap so the wrap-around difference is correct.
    turn = heading[-1] - heading[0]
    total_turn = 2 * np.pi * np.sign(turn) if abs(turn) > np.pi else 0.0
    dh = np.diff(heading, append=heading[0] + total_turn)
    k = dh / np.maximum(ds, 1e-6)
    k = 0.5 * (k + np.roll(k, 1))  # centre on the point
    k = median_filter(k, size=5, mode="wrap")
    sigma = smoothing_m / max(float(np.median(ds)), 1e-6)
    k = gaussian_filter1d(k, sigma, mode="wrap")
    return np.clip(k, -1.0 / MIN_RADIUS_M, 1.0 / MIN_RADIUS_M)


def _grip_left(car: Car, v: float, k_abs: float) -> float:
    """Longitudinal grip (m/s^2) left after cornering: the friction circle."""
    total = car.mu * (G + car.downforce_k * v * v)
    lateral = v * v * k_abs
    return float(np.sqrt(max(total * total - lateral * lateral, 0.0)))


def simulate(x: np.ndarray, y: np.ndarray, car: Car, k: np.ndarray | None = None) -> QssResult:
    """Fastest possible speed at every point of the closed line (x, y)."""
    ds = segment_lengths(x, y)
    k_abs = np.abs(curvature(x, y) if k is None else k)
    n = len(ds)

    denom = k_abs - car.mu * car.downforce_k
    with np.errstate(divide="ignore", invalid="ignore"):
        v_corner = np.where(denom > 1e-9, np.sqrt(car.mu * G / denom), MAX_SPEED_MS)
    v_corner = np.minimum(v_corner, MAX_SPEED_MS)

    # Plain floats in the loops: much faster than indexing numpy arrays element by element.
    vc = v_corner.tolist()
    kl = k_abs.tolist()
    dl = ds.tolist()
    power_per_mass = car.power_w / car.mass_kg
    drag_k = car.drag_k

    v_accel = [0.0] * n
    cur = min(vc)
    for _ in range(2):
        for i in range(n):
            cur = min(cur, vc[i])
            v_accel[i] = cur
            traction = car.drive_grip_share * _grip_left(car, cur, kl[i])
            accel = min(power_per_mass / max(cur, 1.0), traction)
            cur = (max(cur * cur + 2.0 * (accel - drag_k * cur * cur) * dl[i], 0.0)) ** 0.5

    v_brake = [0.0] * n
    cur = min(vc)
    for _ in range(2):
        for i in range(n - 1, -1, -1):
            cur = min(cur, vc[i])
            v_brake[i] = cur
            decel = car.brake_grip_share * _grip_left(car, cur, kl[i]) + drag_k * cur * cur
            cur = (cur * cur + 2.0 * decel * dl[i - 1]) ** 0.5

    va = np.asarray(v_accel)
    vb = np.asarray(v_brake)
    return QssResult(v_corner, va, vb, np.minimum(va, vb), ds)


def calibrate(
    x: np.ndarray, y: np.ndarray, speed_ms: np.ndarray, lap_time_s: float, lift_to_drag: float = 3.2
) -> Car:
    """A car that matches a real lap: its top speed and its lap time on the same line.

    - Drag: at top speed all engine power goes into beating drag, P = 0.5 rho CdA v^3.
    - Downforce: a typical F1 lift-to-drag ratio of about 3.2.
    - Grip: solved so the simulated lap time equals the real one.
    """
    base = Car()
    v_top = float(np.percentile(speed_ms, 99.5))
    cda = 2.0 * base.power_w / (RHO * v_top**3)
    car = replace(base, cla=lift_to_drag * cda, cda=cda)
    k = curvature(x, y)

    def gap(mu: float) -> float:
        return simulate(x, y, replace(car, mu=mu), k).lap_time - lap_time_s

    lo, hi = 0.6, 4.0
    if gap(lo) * gap(hi) > 0:  # cannot match; keep the default grip
        return car
    return replace(car, mu=brentq(gap, lo, hi, xtol=1e-4))
