"""The "machine" side of Man vs Machine: building the simulated perfect lap.

1. **Digital twin.** `physics.calibrate` fits a point-mass car to the real lap: drag from
   its top speed, grip so that the car driven perfectly on the reference line matches the
   real lap time.
2. **Racing line.** `optimizer.optimise_line` uses a genetic algorithm to find a faster
   line within a narrow corridor around the reference line.
3. **Perfect lap.** The twin drives the optimised line at the limit everywhere
   (`physics.simulate`).

Why a narrow corridor: F1's position data is snapped to one shared reference line (every
driver's path lies within centimetres of it), and that line already follows the racing
line. Track edges are not in the data, so the optimiser may only refine the line.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import TrackGeometry
from .optimizer import GAConfig, OptimizationResult, line_from_offsets, optimise_line
from .physics import Car, QssResult, calibrate, simulate

DEFAULT_CORRIDOR_M = 0.75


@dataclass
class SimulatedLap:
    model: str
    description: str
    car: Car
    corridor_m: float
    x: np.ndarray  # racing line, metres
    y: np.ndarray
    offsets: np.ndarray  # racing line relative to the reference line, metres
    qss: QssResult  # speed limits and final speed on the racing line
    optimization: OptimizationResult

    @property
    def speed_ms(self) -> np.ndarray:
        return self.qss.v

    @property
    def lap_time(self) -> float:
        return self.qss.lap_time


def perfect_lap(
    geom: TrackGeometry,
    human_speed_ms: np.ndarray,
    reference_lap_time: float,
    corridor_m: float = DEFAULT_CORRIDOR_M,
    config: GAConfig | None = None,
) -> SimulatedLap:
    car = calibrate(geom.x, geom.y, human_speed_ms, reference_lap_time)
    cfg = config or GAConfig(corridor_m=corridor_m, mutation_m=0.5 * corridor_m)
    opt = optimise_line(geom, car, cfg)
    x, y = line_from_offsets(geom, opt.offsets)
    qss = simulate(x, y, car)
    return SimulatedLap(
        model="physics",
        description=(
            "Point-mass car calibrated to the real lap (grip, downforce, drag, power), "
            f"driven at the limit on a racing line optimised within ±{cfg.corridor_m:g} m of "
            "the reference line by a genetic algorithm."
        ),
        car=car,
        corridor_m=cfg.corridor_m,
        x=x,
        y=y,
        offsets=opt.offsets,
        qss=qss,
        optimization=opt,
    )
