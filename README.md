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

# rerun the simulation on the bundled laps (no download or F1TV account needed)
python -m perfectlap.export --source bundled --year 2023
# or rebuild everything from FastF1 (needs F1TV, see Data below)
python -m perfectlap.export --year 2023
```

Add `--model baseline` to either export to get the original placeholder model instead.

## Project layout

```
backend/                 Python package `perfectlap` (FastAPI + FastF1 + NumPy)
  src/perfectlap/
    calendar.py          circuits and the seasons available
    data.py              loads a qualifying session and picks the reference lap
    geometry.py          track centreline, normals, edges and curvature from position data
    laptime.py           lap and sector times from a speed profile
    vehicle.py           the car: grip, downforce, braking, power, drag, fitted from a lap
    simulation.py        the "machine": the lap-time solver and the models built on it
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
4. **The car.** `vehicle.py` treats the car as a point mass. Downforce loads the tyres
   more as speed rises, so cornering, braking and traction grip each grow with v². The
   car's numbers are fitted from the reference lap itself:
   - **engine power and drag** from full-throttle acceleration on the straights;
   - **downforce** as 3.5 × the drag (a typical lift-to-drag ratio for a 2023 car);
   - **cornering grip** from the peak lateral acceleration (v² × path curvature) in each
     corner;
   - **braking and traction grip** from straight-line braking and low-speed acceleration.

   So the machine drives the same car, with the same setup, as the human.
5. **Path curvature.** Position data arrives about four times a second, so curvature needs
   care: the path is re-spaced by real arc length, then smoothed over about 0.8 s of
   travel. That's ~10 m in a hairpin and ~65 m at 300 km/h.
6. **Simulated lap.** `simulation.py` finds the fastest speed the car allows at every metre
   of the reference driver's line:
   - **Corner speed limit:** set by the grip at each point.
   - **Forward pass:** accelerate as hard as the engine and the grip left over from
     cornering allow (friction ellipse).
   - **Backward pass:** do the same with the brakes, so the car is slow enough at every
     corner.

   Two guard rails keep the result honest, because single corners can't be measured
   precisely from this data:
   - Outside the human's braking zones, the machine is never more than 2% faster than the
     human at any point.
   - The machine is never slower than the human. Where the model is more cautious than the
     driver, the same car on the same line has already shown that speed is possible.

   The machine gains time by braking later and harder, carrying more speed where the grip
   has room, and getting on the power sooner: 0.1–1.1 s on the 2023 laps.

   A racing-line optimiser (letting the machine choose its own line) is next. The old
   placeholder model is still available as `--model baseline`.

## Data

The bundled results use **2023 qualifying** for 13 circuits. F1's live-timing archive, which
FastF1 downloads from, now requires a signed-in F1TV subscription. If you have one, set
`F1_USERNAME` and `F1_PASSWORD` in your environment and FastF1 will sign in for you; then
run `python -m perfectlap.export --year 2025`. Downloaded sessions are cached locally
(`%LOCALAPPDATA%\PerfectLap\fastf1` on Windows, `~/.cache/PerfectLap/fastf1` elsewhere,
or `PERFECTLAP_CACHE_DIR`).

This project is not affiliated with Formula 1. F1 data is used for educational purposes.
