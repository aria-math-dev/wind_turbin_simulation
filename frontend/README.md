# Galeform · MDP Wind & Coastal Surge 3D Interface

Next.js App Router frontend connected to Neon's FastAPI v2.0.0 backend (`backend/main.py`).
Uses TypeScript, Tailwind CSS v4, React Three Fiber, Drei, and Three.js.

## Run locally

Start the backend API on port `8000` (from repo root):

```sh
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Then start the frontend:

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. Next.js proxies `/api/simulate`, `/api/health`, and `/api/v1/:path*` to `SIMULATION_API_URL` (default `http://127.0.0.1:8000`).

## Features

- **Real 360° 3D Simulation (`SimulationCanvas.tsx`, `lib/building.ts`, `lib/flow.ts`):** Sends `wind.angle_deg` and `wind.standard` (`is875` / `asce7`) directly to the backend. The building remains fixed in world coordinates while streamlines, IDW pressure heatmaps, force vector arrows, and shallow-water surge run-up rotate cleanly around it.
- **API-Driven Surface Pressure Heatmaps:** Paints parametric buildings (`flat`, `flat_parapet`, `gable`, `hip`) and uploaded STL/OBJ meshes using the solver’s sparse `wind.surfaces` sample points (`point_m`, `pressure_kpa`).
- **2D Shallow-Water Surge Surface:** Renders `surge.grid` (`x_m`, `y_m`, `depth_m[i][j]`) as a displaced 3D water mesh with normalized run-up depth coloring, plus breaking-wave and debris toggles.
- **STL / OBJ Uploads:** Drag-and-drop or file picker (`.stl` / `.obj`, closed Z-up solid in metres, max 1.4 MB) previewed client-side and analyzed via the backend mesh pipeline.
- **Adjustable Dimensions & Shaping:** Interactive sliders for width, depth, height, corner chamfer, taper ratio, roof type/pitch, stilt height/shape/count, dead load (for overturning FoS), and live Material DB dropdowns (`GET /api/v1/materials`).
- **Comparison Dashboard & 360° Polar Wind Sweep (`CompareDashboard.tsx`):** Calls `POST /api/v1/compare` and `POST /api/v1/wind/sweep` to rank archetypes, show percent load deltas and estimated envelope costs, and inspect critical wind azimuths on an interactive polar chart.
- **Simulation History (`HistoryPanel.tsx`):** Save, filter, reload, and delete runs in the backend SQLite store (`/api/v1/simulations`).
- **Engineering Reports (`ReportDrawer.tsx`):** Exports JSON, Markdown, and CSV directly via `POST /api/v1/reports` plus self-contained HTML reports.
- **Responsive Layout:** Adapts from `390×844` mobile to desktop and widescreen with zero horizontal overflow.

The pressure scale stays fixed between −5 and +5 kPa, with saturated endpoints. Read zone values in the report. Disable **Surge follows wind** to specify a separate surge direction. Imported meshes require server validation before rendering. Saving and comparing designs require parametric geometry. The public UI hides history when the API disables it.

Run `npm test` against an active build and backend. For the Compose stack use `DEMO=1 E2E_URL=http://127.0.0.1:8080 npm test`. Set `CHROME_PATH` for an installed Chromium-based browser or install Playwright Chromium.
