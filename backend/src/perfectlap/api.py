"""HTTP API for the web app.

Run locally with:  uvicorn perfectlap.api:app --reload
Interactive docs:  http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__
from .analysis import analyse
from .calendar import DEFAULT_SEASON, SEASONS, get_track, tracks_for
from .data import load_reference_lap

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(
    title="The Perfect Lap API",
    version=__version__,
    description="Real F1 qualifying telemetry compared with a simulated minimum-time lap.",
)

# The Vite dev server runs on its own port; allow it (and any extra origins from the env).
_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_origins += [o for o in os.getenv("PERFECTLAP_CORS_ORIGINS", "").split(",") if o]
app.add_middleware(
    CORSMiddleware, allow_origins=_origins, allow_methods=["GET"], allow_headers=["*"]
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/seasons")
def list_seasons() -> dict:
    return {"default": DEFAULT_SEASON, "seasons": sorted(SEASONS)}


@app.get("/api/tracks")
def list_tracks(year: int = DEFAULT_SEASON) -> list[dict]:
    return [t.to_dict() for t in tracks_for(year)]


@lru_cache(maxsize=32)
def _cached_analysis(slug: str, year: int) -> dict:
    track = get_track(slug, year)
    assert track is not None
    return analyse(load_reference_lap(track))


@app.get("/api/tracks/{slug}/analysis")
def track_analysis(slug: str, year: int = DEFAULT_SEASON) -> dict:
    if get_track(slug, year) is None:
        raise HTTPException(status_code=404, detail=f"No track '{slug}' in {year}")
    try:
        return _cached_analysis(slug, year)
    except Exception as exc:  # FastF1 network or data problems
        log.exception("Analysis failed for %s %s", year, slug)
        raise HTTPException(status_code=502, detail=f"Could not load data: {exc}") from exc


# In production the built frontend is served from the same process.
_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
