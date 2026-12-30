# MDP Wind & Coastal Surge Engineering API

Run from the repository root with Python 3.11+ (Windows: `.venv\Scripts\python.exe`):

```sh
python -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pytest -v -s backend/tests
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Use `python -m backend.benchmark` in the activated environment with `OPENBLAS_NUM_THREADS=1` for the numerical checks. The private app assumes a trusted local operator. Use the [stateless deployment](../docs/deployment.md) for shared demonstrations.

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.
Full API contract: [docs/api_contract.md](../docs/api_contract.md) | Assumptions & benchmarks: [docs/assumptions_and_benchmarks.md](../docs/assumptions_and_benchmarks.md) | Physics spec: [docs/physics_spec.md](../docs/physics_spec.md).

## Core Capabilities

- **360-Degree Wind Physics (`backend/wind_solver.py`):** Arbitrary azimuth (`angle_deg`), dual-standard profiles (IS 875 Part 3:2015 & ASCE 7-22), Jacobi-PCG potential-flow solver (`48x32x32`), unscaled internal $C_{pi}$, 3D wind force & overturning moment integration, and 360-degree directional sweeps (`POST /api/v1/wind/sweep`).
- **Coastal Storm-Surge Loading (`backend/surge_solver.py`):** 2nd-order SSP-RK2 shallow-water run-up solver (`40x30`) with Kurganov-Petrova wet/dry desingularization, circular/square stilt hydrodynamic drag, exact trapezoidal hydrostatic wall load & lever arm, ASCE 7 / FEMA P-55 breaking wave slam, debris impact, buoyancy uplift, and surge overturning moments.
- **Unified Risk & Overturning Assessment (`backend/risk_engine.py`):** Evaluates cladding/roof utilization, combined 3D vector base shear & overturning moments, optional gravity restoring safety factor (`dead_load_kpa`), risk ratings, and mitigation recommendations.
- **Material Databases (`backend/materials.py`, `config/materials_db.json`):** Queryable catalog of glass facades, roof panels, and structural stilt systems (`GET/POST /api/v1/materials`).
- **Simulation History (`backend/storage.py`):** SQLite-backed run persistence (`MDP_DB_PATH` configurable) with filtering and retrieval (`GET/DELETE /api/v1/simulations`).
- **Design Comparisons (`backend/comparison.py`):** Rank 2–10 inline candidates or saved simulations with percent load reductions and envelope cost deltas (`POST /api/v1/compare`).
- **Engineering Report APIs (`backend/reporting.py`):** Export structured `json`, `markdown`, or `csv` engineering reports (`GET /api/v1/reports/{id}`, `POST /api/v1/reports`).
- **Backward Compatibility:** `GET /health` and `POST /simulate` support the frontend client (`http://localhost:3000`).
