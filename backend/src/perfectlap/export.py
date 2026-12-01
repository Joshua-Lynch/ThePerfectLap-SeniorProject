"""Precompute every analysis for a season and write it as static JSON for the frontend.

The deployed web app reads these files instead of calling FastF1, so visitors never wait
for downloads and no F1TV account is needed to use it.

    python -m perfectlap.export --year 2023 --out ../frontend/public/data

Writes:
    <out>/index.json          seasons, plus one summary card per track
    <out>/<year>/<slug>.json  the full analysis for one track

With `--source bundled`, the reference laps are read back from the files already in
<out>/<year>/ instead of FastF1, so a new simulation model can be run on every track with
no download and no F1TV account:

    python -m perfectlap.export --source bundled --year 2023
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np

from .analysis import analyse
from .calendar import DEFAULT_SEASON, SEASONS, tracks_for
from .data import load_bundled_lap, load_reference_lap
from .simulation import DEFAULT_MODEL, MODELS

log = logging.getLogger("perfectlap.export")

OUTLINE_POINTS = 240  # enough for a crisp thumbnail of the circuit


def _outline(analysis: dict) -> dict:
    """A downsampled centreline for track cards on the home page."""
    x = np.asarray(analysis["geometry"]["center"]["x"])
    y = np.asarray(analysis["geometry"]["center"]["y"])
    idx = np.linspace(0, len(x) - 1, OUTLINE_POINTS).round().astype(int)
    return {"x": np.round(x[idx], 0).tolist(), "y": np.round(y[idx], 0).tolist()}


def summary_card(analysis: dict) -> dict:
    ref, sim = analysis["reference"], analysis["simulated"]
    return {
        **analysis["track"],
        "driver": ref["driver"],
        "driver_name": ref["driver_name"],
        "team": ref["team"],
        "team_color": ref["team_color"],
        "lap_time": ref["lap_time"],
        "simulated_lap_time": sim["lap_time"],
        "length_m": analysis["geometry"]["length_m"],
        "corner_count": len(analysis["corners"]),
        "rotation_deg": analysis["geometry"]["rotation_deg"],
        "outline": _outline(analysis),
    }


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")


def export_season(
    year: int, out: Path, source: str = "fastf1", model: str = DEFAULT_MODEL
) -> list[dict]:
    cards = []
    for track in tracks_for(year):
        path = out / str(year) / f"{track.slug}.json"
        try:
            if source == "bundled":
                if not path.exists():
                    log.info("No bundled data for %s %s", year, track.slug)
                    continue
                ref = load_bundled_lap(path)
            else:
                ref = load_reference_lap(track)
            analysis = analyse(ref, model=model)
        except Exception:  # keep going; one missing session should not stop the export
            log.exception("Skipping %s %s", year, track.slug)
            continue
        _write_json(path, analysis)
        cards.append(summary_card(analysis))
        log.info(
            "Wrote %s %s: reference %.3fs, simulated %.3fs",
            year,
            track.slug,
            analysis["reference"]["lap_time"],
            analysis["simulated"]["lap_time"],
        )
    return cards


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--year",
        type=int,
        action="append",
        choices=sorted(SEASONS),
        help=f"season to export (repeatable, default {DEFAULT_SEASON})",
    )
    parser.add_argument("--out", type=Path, default=Path("../frontend/public/data"))
    parser.add_argument(
        "--source",
        choices=("fastf1", "bundled"),
        default="fastf1",
        help="where the reference laps come from: FastF1, or the files already in --out",
    )
    parser.add_argument("--model", choices=MODELS, default=DEFAULT_MODEL)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    index_path = args.out / "index.json"
    index = json.loads(index_path.read_text("utf-8")) if index_path.exists() else {"seasons": {}}
    for year in args.year or [DEFAULT_SEASON]:
        cards = export_season(year, args.out, source=args.source, model=args.model)
        if cards:
            index["seasons"][str(year)] = cards
    index["default_season"] = DEFAULT_SEASON
    _write_json(index_path, index)
    log.info("Index: %s", {y: len(c) for y, c in index["seasons"].items()})


if __name__ == "__main__":
    main()
