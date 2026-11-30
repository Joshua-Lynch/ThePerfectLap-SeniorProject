"""Racing-line optimisation with a genetic algorithm.

A racing line is described by a sideways offset from the reference line at control points
spaced along the lap; a smooth periodic spline fills in between. The line may move up to
`corridor_m` either side of the reference line.

Each candidate line is scored by driving it with the physics model (`physics.simulate`),
so the fitness is simply its lap time. The genetic algorithm then repeats:

1. **Select** parents with small tournaments (the faster of a few random lines wins).
2. **Cross over** two parents by swapping a stretch of track between them, so a good
   solution for one corner can combine with a good solution for another.
3. **Mutate** a few control points by a small random amount, shrinking over time.
4. **Keep the best** lines unchanged into the next generation (elitism).

A tiny penalty on how much the line wiggles breaks ties: on a straight, moving the line
costs no time, so without it the line would drift randomly there.

Snapshots of the best line are kept so the frontend can animate the search.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.interpolate import CubicSpline

from .geometry import TrackGeometry
from .physics import Car, simulate

DEFAULT_CORRIDOR_M = 3.0
CONTROL_SPACING_M = 40.0
SNAPSHOT_GENERATIONS = (0, 1, 2, 3, 5, 8, 12, 18, 25, 35, 50)


@dataclass
class GAConfig:
    corridor_m: float = DEFAULT_CORRIDOR_M
    control_spacing_m: float = CONTROL_SPACING_M
    population: int = 40
    generations: int = 60
    elite: int = 2
    tournament: int = 3
    mutation_m: float = 0.8  # initial mutation size, shrinks to 20% by the last generation
    mutation_rate: float = 0.08  # share of control points mutated per child
    smoothness_weight: float = 0.01  # seconds per m^2 of offset change between control points
    seed: int = 7


@dataclass
class OptimizationResult:
    offsets: np.ndarray  # best line, metres from the reference line at every grid point
    lap_time: float
    reference_lap_time: float
    history: list[float] = field(default_factory=list)  # best lap time per generation
    snapshots: list[tuple[int, float, np.ndarray]] = field(default_factory=list)


def spline_basis(distance: np.ndarray, spacing_m: float) -> np.ndarray:
    """Matrix B so that B @ control_offsets gives a smooth closed offset curve."""
    length = float(distance[-1] - distance[0]) + float(distance[1] - distance[0])
    m = max(8, int(round(length / spacing_m)))
    knots = np.linspace(0.0, length, m + 1)
    s = distance - distance[0]
    basis = np.empty((len(s), m))
    for j in range(m):
        unit = np.zeros(m + 1)
        unit[j] = 1.0
        if j == 0:
            unit[m] = 1.0  # periodic: the last knot is the first one again
        basis[:, j] = CubicSpline(knots, unit, bc_type="periodic")(s)
    return basis


def line_from_offsets(geom: TrackGeometry, offsets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return geom.x + geom.nx * offsets, geom.y + geom.ny * offsets


def optimise_line(
    geom: TrackGeometry, car: Car, config: GAConfig | None = None
) -> OptimizationResult:
    cfg = config or GAConfig()
    rng = np.random.default_rng(cfg.seed)
    basis = spline_basis(geom.distance, cfg.control_spacing_m)
    n_ctrl = basis.shape[1]
    limit = cfg.corridor_m

    def offsets_of(genes: np.ndarray) -> np.ndarray:
        return np.clip(basis @ genes, -limit, limit)

    def lap_time(genes: np.ndarray) -> float:
        x, y = line_from_offsets(geom, offsets_of(genes))
        return simulate(x, y, car).lap_time

    def evaluate(genes: np.ndarray) -> tuple[float, float]:
        """(score to minimise, lap time). Score = lap time + wiggle penalty."""
        t = lap_time(genes)
        wiggle = float(np.sum((genes - np.roll(genes, 1)) ** 2))
        return t + cfg.smoothness_weight * wiggle, t

    reference_time = lap_time(np.zeros(n_ctrl))

    # Start from the reference line plus gentle, smooth random variations of it.
    noise = rng.normal(0.0, limit / 3, size=(cfg.population, n_ctrl))
    pop = 0.5 * noise + 0.25 * np.roll(noise, 1, axis=1) + 0.25 * np.roll(noise, -1, axis=1)
    pop = pop.clip(-limit, limit)
    pop[0] = 0.0
    scored = [evaluate(g) for g in pop]
    fitness = np.array([sc for sc, _ in scored])
    times = np.array([t for _, t in scored])

    history: list[float] = []
    snapshots: list[tuple[int, float, np.ndarray]] = []

    for gen in range(cfg.generations + 1):
        order = np.argsort(fitness)
        pop, fitness, times = pop[order], fitness[order], times[order]
        history.append(float(times[0]))
        if gen in SNAPSHOT_GENERATIONS or gen == cfg.generations:
            snapshots.append((gen, float(times[0]), offsets_of(pop[0])))
        if gen == cfg.generations:
            break

        sigma = cfg.mutation_m * (1.0 - 0.8 * gen / cfg.generations)
        children = [pop[i].copy() for i in range(cfg.elite)]
        while len(children) < cfg.population:
            a, b = (_tournament(rng, fitness, cfg.tournament) for _ in range(2))
            child = _crossover(rng, pop[a], pop[b])
            mask = rng.random(n_ctrl) < cfg.mutation_rate
            child[mask] += rng.normal(0.0, sigma, size=mask.sum())
            children.append(child.clip(-limit, limit))
        pop = np.array(children)
        scored = [evaluate(g) for g in pop[cfg.elite :]]
        fitness = np.concatenate([fitness[: cfg.elite], [sc for sc, _ in scored]])
        times = np.concatenate([times[: cfg.elite], [t for _, t in scored]])

    best = pop[0]
    return OptimizationResult(
        offsets=offsets_of(best),
        lap_time=float(times[0]),
        reference_lap_time=reference_time,
        history=history,
        snapshots=snapshots,
    )


def _tournament(rng: np.random.Generator, fitness: np.ndarray, size: int) -> int:
    picks = rng.integers(0, len(fitness), size=size)
    return int(picks[np.argmin(fitness[picks])])


def _crossover(rng: np.random.Generator, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Copy `a`, then take a random stretch of track (wrapping round the lap) from `b`."""
    n = len(a)
    start = int(rng.integers(0, n))
    span = int(rng.integers(1, n // 2 + 1))
    idx = (start + np.arange(span)) % n
    child = a.copy()
    child[idx] = b[idx]
    return child
