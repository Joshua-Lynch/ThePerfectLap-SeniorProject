import numpy as np
import pytest

from perfectlap.geometry import build_geometry
from perfectlap.laptime import cumulative_time, lap_time, sector_times


def test_constant_speed_lap_time():
    distance = np.linspace(0, 5000, 2501)
    assert lap_time(distance, np.full_like(distance, 50.0)) == pytest.approx(100.0)


def test_constant_acceleration_is_exact():
    # From rest-ish at 10 m/s, accelerating at 5 m/s^2 over 1000 m.
    distance = np.linspace(0, 1000, 501)
    v = np.sqrt(10.0**2 + 2 * 5.0 * distance)
    expected = (v[-1] - 10.0) / 5.0
    assert lap_time(distance, v) == pytest.approx(expected, rel=1e-4)


def test_cumulative_starts_at_zero_and_increases():
    distance = np.linspace(0, 100, 51)
    cum = cumulative_time(distance, np.linspace(20, 80, 51))
    assert cum[0] == 0.0
    assert np.all(np.diff(cum) > 0)


def test_sector_times_sum_to_lap():
    distance = np.linspace(0, 3000, 1501)
    cum = cumulative_time(distance, np.full_like(distance, 60.0))
    sectors = sector_times(distance, cum, (1000.0, 2000.0))
    assert sum(sectors) == pytest.approx(cum[-1])
    assert sectors == pytest.approx([1000 / 60] * 3)


def test_geometry_of_a_circle():
    radius_m = 500.0
    theta = np.linspace(0, 2 * np.pi, 4000)
    distance = radius_m * theta
    # FastF1 positions are in decimetres.
    geom = build_geometry(distance, radius_m * 10 * np.cos(theta), radius_m * 10 * np.sin(theta))
    assert geom.length == pytest.approx(2 * np.pi * radius_m, abs=2.0)
    # Normals have unit length and, driving anticlockwise, point to the centre.
    assert np.allclose(np.hypot(geom.nx, geom.ny), 1.0, atol=1e-3)
    inward = -(geom.nx * geom.x + geom.ny * geom.y) / radius_m
    assert np.all(inward[5:-5] > 0.99)
