"""The bundled 2023 analyses: rebuilding reference laps from them and running the models."""

import json
from pathlib import Path

import numpy as np
import pytest

from perfectlap.analysis import analyse
from perfectlap.data import load_bundled_lap, reference_lap_from_analysis
from perfectlap.simulation import MAX_SPEED_GAIN

DATA = Path(__file__).resolve().parents[2] / "frontend" / "public" / "data" / "2023"
TRACKS = sorted(DATA.glob("*.json"))

pytestmark = pytest.mark.skipif(not TRACKS, reason="bundled data not found")


@pytest.fixture(scope="module")
def monaco():
    original = json.loads((DATA / "monaco.json").read_text("utf-8"))
    return original, analyse(reference_lap_from_analysis(original))


def test_reference_lap_survives_the_round_trip(monaco):
    original, rerun = monaco
    for key in ("distance_m", "human_speed_kmh", "throttle_pct", "gear"):
        assert rerun["traces"][key] == original["traces"][key]
    assert rerun["reference"] == original["reference"]
    assert rerun["geometry"]["center"] == original["geometry"]["center"]
    assert [c["label"] for c in rerun["corners"]] == [c["label"] for c in original["corners"]]


def test_rerunning_is_stable(monaco):
    _, rerun = monaco
    again = analyse(reference_lap_from_analysis(rerun))
    assert again["traces"] == rerun["traces"]
    assert again["simulated"] == rerun["simulated"]


def test_physics_lap_is_a_little_faster_never_slower(monaco):
    _, a = monaco
    ref, sim = a["reference"]["lap_time"], a["simulated"]["lap_time"]
    assert a["simulated"]["model"] == "physics"
    assert 0.97 * ref < sim < ref
    human = np.array(a["traces"]["human_speed_kmh"])
    machine = np.array(a["traces"]["ai_speed_kmh"])
    brake = np.array(a["traces"]["brake"])
    assert np.all(machine >= human - 0.1)  # rounding to 0.1 km/h
    off_brakes = brake == 0
    assert np.all(machine[off_brakes] <= human[off_brakes] * (1 + MAX_SPEED_GAIN) + 0.1)
    assert np.all(np.diff(a["traces"]["delta_s"]) <= 1e-3)  # gap only ever grows


def test_report_describes_the_fitted_car(monaco):
    _, a = monaco
    params = a["report"]["model"]["parameters"]
    assert 1.5 < params["cornering_g_100kmh"] < params["cornering_g_250kmh"] < 8
    assert 300 < params["power_kw"] < 800
    assert a["report"]["limitations"]


def test_baseline_model_is_still_available(monaco):
    original, _ = monaco
    a = analyse(reference_lap_from_analysis(original), model="baseline")
    assert a["simulated"]["model"] == "baseline"
    assert a["report"]["model"]["parameters"] == {}


@pytest.mark.parametrize("path", TRACKS, ids=[p.stem for p in TRACKS])
def test_every_track_gains_less_than_three_percent(path):
    a = analyse(load_bundled_lap(path))
    gap = a["simulated"]["lap_time"] / a["reference"]["lap_time"] - 1
    assert -0.03 < gap < 0
