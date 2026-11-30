import numpy as np
import pytest

from perfectlap.geometry import build_geometry
from perfectlap.optimizer import GAConfig, optimise_line
from perfectlap.physics import RHO, Car, G, calibrate, curvature, simulate


def circle(radius_m: float, step_m: float = 2.0):
    n = int(2 * np.pi * radius_m / step_m)
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return radius_m * np.cos(t), radius_m * np.sin(t)


def stadium(straight_m: float = 800.0, radius_m: float = 60.0, step_m: float = 2.0):
    """Two straights joined by two half circles: a closed lap with real braking zones."""
    pts = []
    for x in np.arange(0, straight_m, step_m):
        pts.append((x, -radius_m))
    for a in np.arange(-np.pi / 2, np.pi / 2, step_m / radius_m):
        pts.append((straight_m + radius_m * np.cos(a), radius_m * np.sin(a)))
    for x in np.arange(straight_m, 0, -step_m):
        pts.append((x, radius_m))
    for a in np.arange(np.pi / 2, 3 * np.pi / 2, step_m / radius_m):
        pts.append((radius_m * np.cos(a), radius_m * np.sin(a)))
    xy = np.array(pts)
    return xy[:, 0], xy[:, 1]


def test_curvature_of_a_circle():
    x, y = circle(100.0)
    k = curvature(x, y)
    assert np.allclose(np.abs(k), 1 / 100.0, rtol=0.02)


def test_constant_radius_speed_matches_the_grip_formula():
    radius = 100.0
    x, y = circle(radius)
    car = Car()
    k = 1 / radius
    expected = np.sqrt(car.mu * G / (k - car.mu * car.downforce_k))
    res = simulate(x, y, car)
    assert np.allclose(res.v, expected, rtol=0.02)


def test_speed_never_exceeds_any_limit():
    x, y = stadium()
    res = simulate(x, y, Car())
    assert np.all(res.v <= res.v_corner + 1e-9)
    assert np.all(res.v <= res.v_accel + 1e-9)
    assert np.all(res.v <= res.v_brake + 1e-9)
    # The car must slow down for the bends: slowest in a bend, fastest on a straight.
    assert res.v.min() < 0.6 * res.v.max()


def test_more_grip_means_a_faster_lap():
    x, y = stadium()
    assert simulate(x, y, Car(mu=2.0)).lap_time < simulate(x, y, Car(mu=1.5)).lap_time


def test_calibration_matches_target_lap_time():
    x, y = stadium()
    target = simulate(x, y, Car(mu=1.8)).lap_time * 1.01
    speed = np.full_like(x, 80.0)  # top speed sets the drag only
    car = calibrate(x, y, speed, target)
    assert simulate(x, y, car).lap_time == pytest.approx(target, abs=1e-3)
    assert car.cda == pytest.approx(2 * car.power_w / (RHO * 80.0**3))


def test_optimiser_never_ends_slower_than_the_reference_line():
    x, y = stadium(straight_m=300, radius_m=40)
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    geom = build_geometry(s, x * 10, y * 10)  # build_geometry expects decimetres
    car = Car()
    result = optimise_line(geom, car, GAConfig(corridor_m=2.0, population=12, generations=6))
    assert result.lap_time <= result.reference_lap_time + 1e-9
    assert np.all(np.abs(result.offsets) <= 2.0 + 1e-9)
    assert len(result.history) == 7
