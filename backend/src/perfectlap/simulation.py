"""The "machine" side of Man vs Machine: models that produce a simulated lap.

Every model takes the track geometry (plus the reference lap, for models that start from
it) and returns a speed profile and a racing line on the same distance grid. The rest of
the app only depends on `SimulatedLap`, so models can be swapped without touching the API
or the frontend.

Models:
  physics   (default) a point-mass lap simulation on the reference driver's line. The car
            (grip, downforce, braking, traction, power, drag) is fitted from the reference
            lap (vehicle.fit_car); `solve_speed_profile` then finds the fastest speed the
            car allows at every metre. See `physics_model` for how the measured lap keeps
            the result honest.
  baseline  the original desktop app's placeholder: the reference speed trace smoothed
            and scaled up by 5%. Kept for comparison; it is not a physics model.

The racing-line optimiser (letting the machine choose its own line) comes next.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import savgol_filter

from .geometry import TrackGeometry, path_curvature
from .vehicle import KMH_PER_MS, LIFT_TO_DRAG, CarParams, fit_car

MODELS = ("physics", "baseline")
DEFAULT_MODEL = "physics"

# Position data is too coarse to measure how much grip each corner had to spare (corner
# by corner, the estimate scatters by +-25%). So outside the human's braking zones the
# machine may be at most this much faster than the reference at any point; under braking
# it is free to brake later and harder.
MAX_SPEED_GAIN = 0.02


@dataclass
class SimulatedLap:
    model: str
    description: str
    speed_ms: np.ndarray
    x: np.ndarray  # racing line, metres
    y: np.ndarray
    car: CarParams | None = None
    limitations: list[str] = field(default_factory=list)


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
        limitations=[
            "Not a physics simulation: the speed is the reference lap's, scaled up.",
            "The racing line is the reference driver's.",
        ],
    )


def solve_speed_profile(
    distance: np.ndarray,
    curvature: np.ndarray,
    car: CarParams,
    ceiling: np.ndarray | None = None,
    laps: int = 3,
) -> np.ndarray:
    """Fastest speed (m/s) at every point of a path, for a point-mass car.

    1. Speed limit: the corner speed the grip allows at each point's curvature, and no more
       than `ceiling` where one is given.
    2. Forward pass: from each point, accelerate as hard as the engine allows and as the
       tyre grip left over from cornering allows (friction ellipse), never above the limit.
    3. Backward pass: the same in reverse with the brakes, so the car arrives at every
       corner slow enough to make it.

    A flying lap is a loop, so `laps` copies of the track are solved back to back and the
    middle one is kept: the speed over the line then matches the end of the lap before.
    """
    n = len(distance)
    step = float(np.mean(np.diff(distance)))
    k = np.tile(np.abs(np.asarray(curvature, dtype=float)), laps)
    v = car.corner_speed(k)
    if ceiling is not None:
        v = np.minimum(v, np.tile(np.asarray(ceiling, dtype=float), laps))

    # Plain floats in the loops: they run ~10,000 steps each.
    mu_lat, mu_brake, mu_drive = car.mu_lat, car.mu_brake, car.mu_drive
    lift_k, drag_k, power = car.lift_k, car.drag_k, car.power_per_kg
    g = 9.81

    def grip_left(v2: float, kappa: float) -> float:
        """Share of the longitudinal grip still free after cornering (friction ellipse)."""
        used = v2 * kappa / (mu_lat * (g + lift_k * v2))
        return math.sqrt(1.0 - used * used) if used < 1.0 else 0.0

    for i in range(len(v) - 1):
        vi = v[i]
        v2 = vi * vi
        load = g + lift_k * v2
        drive = min(power / max(vi, 1.0), mu_drive * load * grip_left(v2, k[i]))
        reach = math.sqrt(max(v2 + 2.0 * (drive - drag_k * v2) * step, 0.0))
        if reach < v[i + 1]:
            v[i + 1] = reach

    for i in range(len(v) - 2, -1, -1):
        vn = v[i + 1]
        v2 = vn * vn
        load = g + lift_k * v2
        decel = mu_brake * load * grip_left(v2, k[i + 1]) + drag_k * v2
        reach = math.sqrt(v2 + 2.0 * decel * step)
        if reach < v[i]:
            v[i] = reach

    middle = (laps // 2) * n
    return v[middle : middle + n]


def physics_model(
    geom: TrackGeometry,
    human_speed_kmh: np.ndarray,
    throttle: np.ndarray,
    brake: np.ndarray,
    corner_distances: Sequence[float] = (),
    car: CarParams | None = None,
    max_gain: float = MAX_SPEED_GAIN,
) -> SimulatedLap:
    """Point-mass simulation on the reference line, with the car fitted from the lap.

    The measured lap sets two guard rails around the physics, because the corner shapes
    come from position data too coarse to trust corner by corner:

    * In corners, the machine's cornering speed is the physics corner speed, kept between
      the reference speed and `max_gain` above it. Outside the reference's braking zones
      the machine is never more than `max_gain` faster than the reference.
    * The machine is never slower than the reference at any point: wherever the model is
      more cautious than the driver, the same car on the same line has already shown that
      speed is possible, so the machine keeps it.

    So time is gained by braking later and harder, carrying up to `max_gain` more speed
    where the fitted grip has room to spare, and getting on the power sooner.
    """
    human = np.asarray(human_speed_kmh, dtype=float) / KMH_PER_MS
    brake = np.asarray(brake, dtype=float)
    curvature = path_curvature(geom.x, geom.y, human)
    if car is None:
        car = fit_car(geom.distance, human, curvature, throttle, brake, corner_distances)

    # Cornering speed: the physics, kept within [reference, reference + max_gain]. Feeding
    # the solver the curvature that matches that speed keeps its friction ellipse
    # consistent with it.
    physics = car.corner_speed(curvature)
    corner = physics < car.top_speed
    cornering = np.clip(physics, human, human * (1 + max_gain))
    k_eff = np.abs(curvature)
    k_eff[corner] = car.curvature_for_speed(cornering[corner])

    ceiling = human * (1 + max_gain)
    ceiling[brake > 0] = np.inf  # free to brake later than the human did

    speed = solve_speed_profile(geom.distance, k_eff, car, ceiling)
    speed = np.maximum(speed, human)

    s = car.summary()
    return SimulatedLap(
        model="physics",
        description=(
            "Point-mass lap simulation on the reference driver's line. The car is fitted "
            f"from the reference lap: about {s['cornering_g_100kmh']:.1f} g of cornering "
            f"grip at 100 km/h and {s['cornering_g_250kmh']:.1f} g at 250 km/h, "
            f"{s['braking_g_250kmh']:.1f} g of braking from 250 km/h, "
            f"{s['power_kw']:.0f} kW and a {s['top_speed_kmh']:.0f} km/h top speed. "
            "The machine brakes, corners and accelerates at those limits, staying within "
            f"{max_gain * 100:.0f}% of the reference speed outside braking zones."
        ),
        speed_ms=speed,
        x=geom.x.copy(),
        y=geom.y.copy(),
        car=car,
        limitations=[
            "The racing line is the reference driver's: the machine does not choose its own.",
            "Corner shapes come from position data sampled about 4 times a second, too "
            "coarse to measure each corner's grip on its own; outside braking zones the "
            f"machine is kept within {max_gain * 100:.0f}% of the reference speed.",
            "Tyre grip is one fitted value per lap: no wear, temperature or track evolution.",
            f"Downforce is scaled from the fitted drag (lift-to-drag ratio {LIFT_TO_DRAG:g}).",
            "Engine and ERS are a single fitted power figure; no gears or deployment limits.",
        ],
    )
