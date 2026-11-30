"""Loading real qualifying data with FastF1.

FastF1 keeps every downloaded session in a local cache (about 45 MB per qualifying
session), so a session is only fetched once. Set PERFECTLAP_CACHE_DIR to choose where
that cache lives.

Downloading new sessions from F1's live-timing archive requires a signed-in F1TV
subscription (set F1_USERNAME and F1_PASSWORD in your environment; FastF1 handles the
sign-in). Sessions already in the cache load without an account.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import fastf1
import numpy as np
import pandas as pd

from .calendar import Track

log = logging.getLogger(__name__)

MIN_VALID_LAP_S = 50.0


def default_cache_dir() -> Path:
    env = os.getenv("PERFECTLAP_CACHE_DIR")
    if env:
        return Path(env)
    base = os.getenv("LOCALAPPDATA") or os.path.join(Path.home(), ".cache")
    return Path(base) / "PerfectLap" / "fastf1"


_cache_ready = False


def enable_cache() -> Path:
    global _cache_ready
    path = default_cache_dir()
    if not _cache_ready:
        path.mkdir(parents=True, exist_ok=True)
        fastf1.Cache.configure(cache_dir=str(path))
        _cache_ready = True
    return path


@dataclass
class Corner:
    number: int
    letter: str
    distance: float  # metres from the start line

    @property
    def label(self) -> str:
        return f"T{self.number}{self.letter}"


@dataclass
class ReferenceLap:
    """The fastest valid qualifying lap, plus the telemetry recorded on it."""

    track: Track
    driver: str  # three-letter code, e.g. "VER"
    driver_name: str
    team: str
    team_color: str  # hex without '#'
    lap_time: float
    sectors: list[float]
    sector_boundaries_m: tuple[float, float]
    telemetry: pd.DataFrame  # Distance, X, Y, Speed, Throttle, Brake, nGear, RPM
    corners: list[Corner] = field(default_factory=list)
    rotation_deg: float = 0.0  # rotation that shows the circuit in its usual orientation


def _pick_fastest_valid(laps: pd.DataFrame):
    """Fastest lap with all three sector times and accurate timing."""
    valid = laps[laps["LapTime"].notna()]
    valid = valid[valid["LapTime"].dt.total_seconds() > MIN_VALID_LAP_S]
    valid = valid[
        valid["Sector1Time"].notna() & valid["Sector2Time"].notna() & valid["Sector3Time"].notna()
    ]
    if "IsAccurate" in valid.columns:
        valid = valid[valid["IsAccurate"].fillna(False).astype(bool)]
    if len(valid) == 0:
        return laps.pick_fastest()
    return valid.pick_fastest()


def _sector_boundaries(lap, tel: pd.DataFrame) -> tuple[float, float]:
    """Distance (m) where sector 1 and sector 2 end, from timing vs. telemetry."""
    try:
        session_time = tel["SessionTime"].dt.total_seconds().to_numpy()
        dist = tel["Distance"].to_numpy()
        b1 = float(np.interp(lap["Sector1SessionTime"].total_seconds(), session_time, dist))
        b2 = float(np.interp(lap["Sector2SessionTime"].total_seconds(), session_time, dist))
        if 0 < b1 < b2 < dist[-1]:
            return b1, b2
    except Exception:  # missing columns or NaT
        pass
    # Fall back to splitting by the share of lap time spent in each sector.
    lap_s = lap["LapTime"].total_seconds()
    r1 = lap["Sector1Time"].total_seconds() / lap_s
    r2 = r1 + lap["Sector2Time"].total_seconds() / lap_s
    length = float(tel["Distance"].iloc[-1])
    return r1 * length, r2 * length


@lru_cache(maxsize=8)
def load_reference_lap(track: Track) -> ReferenceLap:
    """Load qualifying for `track` and return its fastest valid lap. Cached in memory."""
    enable_cache()
    log.info("Loading %s %s qualifying", track.year, track.event_name)
    session = fastf1.get_session(track.year, track.event_name, "Q")
    session.load(laps=True, telemetry=True, weather=False, messages=False)

    lap = _pick_fastest_valid(session.laps)
    tel = lap.get_telemetry().add_distance()

    driver = str(lap["Driver"])
    try:
        info = session.get_driver(driver)
        driver_name = str(info.get("FullName") or driver)
        team_color = str(info.get("TeamColor") or "888888")
    except Exception:
        driver_name, team_color = driver, "888888"

    corners: list[Corner] = []
    rotation = 0.0
    try:
        ci = session.get_circuit_info()
        rotation = float(ci.rotation)
        for _, row in ci.corners.iterrows():
            corners.append(
                Corner(int(row["Number"]), str(row.get("Letter") or ""), float(row["Distance"]))
            )
    except Exception:
        log.warning("No circuit info for %s", track.event_name)

    return ReferenceLap(
        track=track,
        driver=driver,
        driver_name=driver_name,
        team=str(lap["Team"]),
        team_color=team_color,
        lap_time=lap["LapTime"].total_seconds(),
        sectors=[lap[f"Sector{i}Time"].total_seconds() for i in (1, 2, 3)],
        sector_boundaries_m=_sector_boundaries(lap, tel),
        telemetry=tel[["Distance", "X", "Y", "Speed", "Throttle", "Brake", "nGear", "RPM"]].copy(),
        corners=corners,
        rotation_deg=rotation,
    )
