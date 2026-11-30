# The Perfect Lap

**Man vs Machine.** Real telemetry from the fastest lap of Formula 1 qualifying, compared with a
simulated lap that pushes the car to its limits. Pick a circuit and see exactly where the
time is: on the straights, under braking, or through the corners.

> Senior Project, Fall 2025 · Joshua Lynch

---

## What it does

- Loads the fastest valid qualifying lap for a circuit (speed, throttle, brake, gear and
  car position, sampled several times a second) using [FastF1](https://docs.fastf1.dev).
- Rebuilds the track from the car's position data: centreline, edges and corners.
- Simulates a lap on the same track and compares the two, metre by metre: lap and sector
  times, speed traces, the running time gap, and the corners where the most time is won.
- Presents it all as a web app: a circuit picker, then an analysis page per track.

## Quick start

You need **Python 3.10+** and **Node.js 20+**.

### 1. Web app only (uses the precomputed results in `frontend/public/data`)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### 2. Backend (to recompute results or use the API)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

pytest                         # run the tests
uvicorn perfectlap.api:app --reload   # API at http://127.0.0.1:8000/docs
python -m perfectlap.export --year 2023   # rewrite frontend/public/data
```

## Project layout

```
backend/                 Python package `perfectlap` (FastAPI + FastF1 + NumPy)
  src/perfectlap/
    calendar.py          circuits and the seasons available
    data.py              loads a qualifying session and picks the reference lap
    geometry.py          track centreline, normals and edges from position data
    laptime.py           lap and sector times from a speed profile
    simulation.py        the "machine": models that produce a simulated lap
    analysis.py          compares the two laps, builds the JSON the app shows
    export.py            writes every analysis as static JSON for the frontend
    api.py               HTTP API
  tests/
frontend/                React + TypeScript + Vite web app
  public/data/           precomputed analyses (one JSON file per circuit)
  src/
legacy/desktop-app/      the original Tkinter desktop version of the project
```

## How it works

1. **Reference lap.** For each circuit the app takes the fastest qualifying lap that has all
   three sector times and accurate timing.
2. **Track geometry.** The car's X/Y position is resampled every 2 m along the lap. The
   direction of travel at each point gives a normal vector, which places the track edges.
3. **Lap time from speed.** Between two points `ds` apart, with speeds `v0` and `v1`, the
   car takes `dt = 2·ds / (v0 + v1)`. Summing `dt` over the lap gives the lap time; the
   running total gives the time at every point, which drives the gap chart and the replay.
4. **Simulated lap.** See `simulation.py`. The current model is a placeholder carried over
   from the desktop version (the reference speed smoothed and raised by 5%). A
   physics-based minimum-time model and a racing-line optimiser are in progress.

## Data

The bundled results use **2023 qualifying** for 13 circuits. F1's live-timing archive, which
FastF1 downloads from, now requires a signed-in F1TV subscription. If you have one, set
`F1_USERNAME` and `F1_PASSWORD` in your environment and FastF1 will sign in for you; then
run `python -m perfectlap.export --year 2025`. Downloaded sessions are cached locally
(`%LOCALAPPDATA%\PerfectLap\fastf1` on Windows, `~/.cache/PerfectLap/fastf1` elsewhere,
or `PERFECTLAP_CACHE_DIR`).

This project is not affiliated with Formula 1. F1 data is used for educational purposes.
