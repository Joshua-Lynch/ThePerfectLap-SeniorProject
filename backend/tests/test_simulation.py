import numpy as np
import pytest

from perfectlap.geometry import path_curvature
from perfectlap.simulation import solve_speed_profile
from perfectlap.vehicle import CarParams, G, fit_car, longitudinal_accel

CAR = CarParams(
    mu_lat=1.8, mu_brake=1.7, mu_drive=1.0, lift_k=2.8e-3, drag_k=8e-4, power_per_kg=650.0
)
STEP = 2.0


def oval(straight_m=800.0, radius_m=60.0, step=STEP):
    """A closed oval driven anticlockwise: straight, half circle, straight, half circle."""
    arc = np.pi * radius_m
    length = 2 * straight_m + 2 * arc
    s = np.arange(0.0, length, step)
    x, y = np.empty_like(s), np.empty_like(s)
    k = np.zeros_like(s)
    for i, d in enumerate(s):
        if d < straight_m:  # bottom straight, heading +x
            x[i], y[i] = d, 0.0
        elif d < straight_m + arc:  # right half circle
            a = (d - straight_m) / radius_m
            x[i], y[i] = straight_m + radius_m * np.sin(a), radius_m - radius_m * np.cos(a)
            k[i] = 1 / radius_m
        elif d < 2 * straight_m + arc:  # top straight, heading -x
            x[i], y[i] = straight_m - (d - straight_m - arc), 2 * radius_m
        else:  # left half circle
            a = (d - 2 * straight_m - arc) / radius_m
            x[i], y[i] = -radius_m * np.sin(a), radius_m + radius_m * np.cos(a)
            k[i] = 1 / radius_m
    corners = [straight_m + arc / 2, 2 * straight_m + 1.5 * arc]
    return s, x, y, k, corners


def test_corner_speed_uses_all_the_grip():
    k = np.array([1 / 15, 1 / 60, 1 / 120])
    v = CAR.corner_speed(k)
    assert np.all(v < CAR.top_speed)
    assert np.allclose(v**2 * k, CAR.lateral(v))
    # Flat-out kinks: downforce outgrows the corner, so only top speed limits the car.
    assert CAR.corner_speed(np.array([1e-4]))[0] == pytest.approx(CAR.top_speed)
    assert np.allclose(CAR.corner_speed(CAR.curvature_for_speed(v)), v)


def test_top_speed_balances_power_and_drag():
    v = CAR.top_speed
    assert CAR.engine(v) == pytest.approx(CAR.drag(v))


def test_steady_corner_runs_just_under_the_grip_limit():
    s = np.arange(0.0, 2000.0, STEP)
    k = np.full_like(s, 1 / 80)
    v = solve_speed_profile(s, k, CAR)
    limit = CAR.corner_speed(k)
    # Some grip has to go into beating drag, so the car settles just below the limit.
    assert np.all(v <= limit + 1e-9)
    assert np.all(v >= 0.99 * limit)


def test_long_straight_reaches_but_never_exceeds_top_speed():
    s = np.arange(0.0, 20000.0, STEP)
    v = solve_speed_profile(s, np.zeros_like(s), CAR)
    assert v.max() <= CAR.top_speed + 1e-9
    assert v.max() == pytest.approx(CAR.top_speed, rel=0.005)


def test_accelerations_stay_within_the_cars_limits():
    s, _, _, k, _ = oval()
    v = solve_speed_profile(s, k, CAR)
    accel = np.diff(v**2) / (2 * STEP)  # constant acceleration between grid points
    v0 = v[:-1]
    most_drive = np.minimum(CAR.engine(v0), CAR.traction(v0)) - CAR.drag(v0)
    most_brake = CAR.braking(v0) + CAR.drag(v0)
    assert np.all(accel <= most_drive + 0.05)
    assert np.all(-accel <= most_brake * 1.02 + 0.05)


def test_braking_starts_before_the_corner_not_in_it():
    s, _, _, k, _ = oval()
    v = solve_speed_profile(s, k, CAR)
    apex = CAR.corner_speed(np.array([1 / 60]))[0]
    entry = int(800 / STEP) - 1  # last point of the first straight
    assert v[entry] == pytest.approx(apex, rel=0.01)
    assert v[entry - 50] > v[entry] + 10  # 100 m earlier the car is much faster


def test_ceiling_is_respected():
    s = np.arange(0.0, 3000.0, STEP)
    ceiling = np.full_like(s, 50.0)
    v = solve_speed_profile(s, np.zeros_like(s), CAR, ceiling)
    assert np.all(v <= 50.0 + 1e-9)


def test_curvature_of_a_circle_with_noise():
    rng = np.random.default_rng(0)
    radius = 120.0
    theta = np.arange(0, 2 * np.pi, 2.0 / radius)
    x = radius * np.cos(theta) + rng.normal(0, 0.05, theta.size)
    y = radius * np.sin(theta) + rng.normal(0, 0.05, theta.size)
    k = path_curvature(x, y, np.full(theta.size, 50.0))
    inner = slice(40, -40)
    assert np.median(k[inner]) == pytest.approx(1 / radius, rel=0.03)


def test_fit_recovers_the_car_that_drove_the_lap():
    s, x, y, k_true, corners = oval()
    v = solve_speed_profile(s, k_true, CAR)
    accel = longitudinal_accel(s, v)
    throttle = np.where(accel > 0.2, 100.0, 0.0)
    brake = np.where(accel < -CAR.drag(v) - 2.0, 1.0, 0.0)
    curvature = path_curvature(x, y, v)

    car = fit_car(s, v, curvature, throttle, brake, corners)

    assert car.power_per_kg == pytest.approx(CAR.power_per_kg, rel=0.10)
    assert car.drag_k == pytest.approx(CAR.drag_k, rel=0.15)
    assert car.mu_lat == pytest.approx(CAR.mu_lat, rel=0.10)
    assert car.mu_brake == pytest.approx(CAR.mu_brake, rel=0.10)


def test_fit_stays_in_range_on_garbage():
    rng = np.random.default_rng(1)
    s = np.arange(0.0, 5000.0, STEP)
    v = rng.uniform(20, 90, s.size)
    car = fit_car(
        s, v, rng.normal(0, 0.05, s.size), rng.uniform(0, 100, s.size), rng.uniform(0, 1, s.size)
    )
    assert 1.2 <= car.mu_lat <= 2.6
    assert 1.2 <= car.mu_brake <= 3.0
    assert car.top_speed * 3.6 > 100
    assert car.lateral(30.0) / G > 1.0
