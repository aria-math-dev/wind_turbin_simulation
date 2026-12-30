# Galeform — Structural Wind & Coastal Surge Workbench

Interactive 3D parametric screening workbench for boundary-layer wind loading (IS 875 Part 3:2015 / ASCE 7-22) and coastal storm-surge forces (FEMA P-55 / ASCE 7 Ch. 5).

## Repository Layout

- `backend/` — FastAPI simulation service (`backend.main:app`):
  - `wind_solver.py`: 360-degree boundary-layer wind profile, Jacobi-PCG 3D potential flow (`48×32×32`), code pressure envelopes, 3D force & overturning moment integration, and 360° directional sweeps.
  - `surge_solver.py`: 2nd-order SSP-RK2 shallow-water run-up solver (`40×30`) with Kurganov-Petrova wet/dry desingularization, circular/square stilt drag, hydrostatic wall forces, breaking wave slam, debris impact, buoyancy, and overturning moments.
  - `risk_engine.py`, `materials.py`, `storage.py`, `comparison.py`, `reporting.py`: Combined 3D vector risk evaluation, material catalog, SQLite run history, multi-variant comparison, and JSON/Markdown/CSV report APIs.
- `frontend/` — Next.js App Router + React Three Fiber CAD workbench with sunlit 3D studio, diverging `RdBu` surface pressure heatmap, 3D streamlines, shallow-water surge mesh, STL/OBJ uploads, pinned design comparisons, 360° polar sweep chart, and runtime `/api/[...path]` backend proxy.
- `config/` — Code constants (`building_codes.json`) and material database (`materials_db.json`).
- `docs/` — Physics specification (`physics_spec.md`), API contract (`api_contract.md`, `openapi.json`), and assumptions/benchmarks (`assumptions_and_benchmarks.md`).

---

## Local Quickstart

### 1. Backend (Python 3.11+)
```sh
python -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pytest -v backend/tests
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (Node.js 22+)
```sh
cd frontend
npm ci
npm run dev
```
Open `http://localhost:3000`. API calls proxy at runtime through `frontend/app/api/[...path]/route.ts` to `SIMULATION_API_URL` (default `http://127.0.0.1:8000`).

---

## Production Deployment

### Backend (Docker — Render / Railway / Fly.io)
Build from the repository root using `Dockerfile`:
```sh
docker build -t galeform-api .
docker run -p 8000:8000 -e MDP_DB_PATH=/data/simulations.db -v galeform_data:/data galeform-api
```
*(Without a mounted volume, `MDP_DB_PATH` defaults to `/tmp/galeform_simulations.db` for ephemeral container uptime.)*

### Frontend (Vercel)
- **Branch:** `main`
- **Root Directory:** `frontend`
- **Node.js Version:** `22.x`
- **Environment Variables:**
  - `SIMULATION_API_URL` — Public HTTPS base URL of your deployed FastAPI backend (no trailing slash), e.g. `https://galeform-api.onrender.com`.
  - `VERCEL_AUTOMATION_BYPASS_SECRET` *(optional)* — Only needed if your backend is hosted on a Vercel project with Deployment Protection enabled.

---

## Scope & Disclaimer
Screening-level computational engineering tool for comparative design studies. It does not replace boundary-layer wind-tunnel testing, full RANS/LES CFD, nonlinear structural FEA, or stamped engineering calculations.
