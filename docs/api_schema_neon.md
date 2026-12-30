# Backend API Schema — `feature/neon-backend` (For Helium & Codex)

**Base URL (local dev):** `http://127.0.0.1:8000`  
**OpenAPI / Swagger UI:** `GET /docs`, `GET /openapi.json`  
**CORS:** Enabled for `http://localhost:3000` (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`).  
**Backward Compatibility:** All v1 endpoints (`GET /health`, `POST /simulate`) preserve exact request/response fields and defaults. All new request fields are optional with backward-compatible defaults (`direction_deg = 0.0`, `stilt_shape = "square"`, `structure = "rcc_m25_frame"`).

---

## 1. Core Simulation & Health

### `GET /health`
Returns `200 OK`:
```json
{ "status": "ok" }
```

### `POST /simulate`
Runs 360-degree wind flow + surface pressure envelope, 2D shallow-water storm-surge, overturning stability, and risk screening.

**Optional Query Parameters:**
- `save: boolean = false` — Persist run to SQLite history and include `"run_id"` in response.
- `name: string | null = null` — Run display name when `save=true`.
- `is_baseline: boolean = false` — Flag run as a baseline reference.

**Request Body (`Simulation`):**
Provide **exactly one** of `building` or `mesh`.
```json
{
  "building": {
    "width": 20.0,
    "depth": 16.0,
    "height": 12.0,
    "corner_chamfer": 2.0,
    "taper_ratio": 0.25,
    "roof_pitch": 30.0,
    "stilt_height": 3.0
  },
  "wind": {
    "speed_m_s": 44.0,
    "terrain": "coastal",
    "direction_deg": 45.0,
    "solver_tolerance": 0.0001,
    "max_iterations": 500
  },
  "surge": {
    "depth_m": 2.0,
    "froude": 0.7,
    "shear_capacity_kn": 600.0,
    "direction_deg": 45.0,
    "stilt_shape": "circular",
    "overturning_capacity_kn_m": 15000.0
  },
  "materials": {
    "glass": "cyclone_laminated_igu_12mm_plus",
    "roof": "standing_seam_cyclone_clips",
    "structure": "rcc_m40_coastal_grade"
  }
}
```
*Uploaded mesh variant:* Replace `building` with `"mesh": { "format": "stl" | "obj", "data_base64": "..." }`.

**Response Body (`200 OK`):**
```json
{
  "wind": {
    "grid_shape": [48, 32, 32],
    "vectors": [[x, y, z, u, v, w]],
    "direction_deg": 45.0,
    "direction_vector": [0.707107, 0.707107, 0.0],
    "solver": {
      "method": "jacobi_pcg",
      "iterations": 75,
      "initial_residual": 12.34,
      "final_residual": 0.0001,
      "relative_residual": 8.1e-06,
      "converged": true,
      "max_divergence": 0.0002,
      "mass_flux_balance_error": 0.001,
      "runtime_ms": 95.4
    },
    "surfaces": [
      { "zone": "roof_corner", "point_m": [x, y, z], "cp": -1.7, "pressure_kpa": -2.14 }
    ],
    "breached": false,
    "overturning": {
      "base_shear_x_kn": 120.5,
      "base_shear_y_kn": 120.5,
      "along_wind_shear_kn": 170.4,
      "cross_wind_shear_kn": 0.0,
      "uplift_force_kn": 210.3,
      "resultant_shear_kn": 170.4,
      "moment_x_kn_m": -980.2,
      "moment_y_kn_m": 980.2,
      "along_wind_moment_kn_m": 1386.2,
      "cross_wind_moment_kn_m": 0.0,
      "torsion_z_kn_m": 0.0,
      "total_overturning_moment_kn_m": 1386.2,
      "center_of_pressure_height_m": 8.135,
      "effective_breadth_m": 25.456,
      "effective_depth_m": 25.456
    }
  },
  "surge": {
    "grid": {
      "x_m": [], "y_m": [], "elapsed_s": 4.2, "depth_m": [[]], "max_depth_m": 2.35
    },
    "direction_deg": 45.0,
    "approach_speed_m_s": 3.1,
    "hydrodynamic_base_shear_kn": 12.4,
    "hydrostatic_kn": 0.0,
    "base_shear_kn": 12.4,
    "overturning": {
      "hydrodynamic_moment_kn_m": 12.4,
      "hydrostatic_moment_kn_m": 0.0,
      "total_overturning_moment_kn_m": 12.4,
      "breaking_wave_moment_kn_m": 60.2,
      "total_with_wave_kn_m": 72.6,
      "moment_x_kn_m": -8.768,
      "moment_y_kn_m": 8.768,
      "effective_lever_arm_m": 1.0,
      "stilt_drag_kn": 12.4,
      "wall_drag_kn": 0.0,
      "effective_breadth_m": 25.456
    },
    "wave_and_debris": {
      "breaking_wave_height_m": 1.56,
      "breaking_wave_force_kn": 30.1,
      "debris_impact_force_kn": 73.0,
      "debris_impact_moment_kn_m": 146.0,
      "buoyancy_uplift_kn": 20.1
    },
    "solver": {
      "method": "hll_ssp_rk2",
      "steps": 48,
      "cfl": 0.42,
      "min_dt_s": 0.05,
      "max_dt_s": 0.09,
      "max_froude_local": 0.92,
      "wet_cell_fraction": 0.94,
      "runtime_ms": 22.1
    }
  },
  "risk": {
    "resilience_score": 43.68,
    "critical_zones": [],
    "surge_assessed": true,
    "overturning_assessed": true,
    "overturning": {
      "wind_moment_kn_m": 1386.2,
      "surge_moment_kn_m": 12.4,
      "combined_moment_x_kn_m": -988.968,
      "combined_moment_y_kn_m": 988.968,
      "combined_moment_kn_m": 1398.6,
      "estimated_dead_weight_kn": 8450.0,
      "estimated_restoring_moment_kn_m": 67600.0,
      "factor_of_safety": 48.334
    },
    "material_summary": {
      "glass": { "id": "cyclone_laminated_igu_12mm_plus", "name": "...", "ultimate_kpa": 6.0 },
      "roof": { "id": "standing_seam_cyclone_clips", "name": "...", "ultimate_kpa": 3.8 },
      "structure": { "id": "rcc_m40_coastal_grade", "name": "...", "coastal_rated": true },
      "estimated_cost_index_usd": 495000.0
    },
    "warnings": []
  }
}
```
*(When `?save=true`, `"run_id": "sim-..."` is appended at top level.)*

---

## 2. Engineering Benchmark Validation

### `GET /benchmarks`
Runs automated V&V benchmarks (`BM-01` through `BM-10`) against `IS 875 (Part 3):2015`, `ASCE 7-22`, and `FEMA P-55`.

**Query Params:** `include_flow: boolean = true` (set `false` for sub-50ms analytical-only check).

**Response (`200 OK`):**
```json
{
  "timestamp_utc": "2026-12-30T12:00:00+00:00",
  "total_benchmarks": 10,
  "passed": 10,
  "failed": 0,
  "all_passed": true,
  "runtime_ms": 380.2,
  "benchmarks": [
    {
      "id": "BM-01",
      "name": "Boundary-Layer Velocity Profile (Coastal, z=50m)",
      "standard": "IS 875 (Part 3):2015 / ASCE 7-22",
      "metric": "V(50m) [m/s]",
      "expected": 57.515,
      "computed": 57.515,
      "abs_error": 0.0,
      "rel_error": 0.0,
      "rel_tolerance": 1e-06,
      "passed": true,
      "notes": "..."
    }
  ]
}
```

---

## 3. Building Material Database

### `GET /materials`
Lists materials grouped by category (`glass_facades`, `roof_panels`, `structural_systems`).  
**Query Params:** `category`, `min_ultimate_kpa`, `coastal_rated` (all optional).

### `GET /materials/{category}/{material_id}`
Returns full engineering properties for a single material (`404` if not found).

### `POST /materials` (`201 Created`)
Registers a custom material (persisted to SQLite and immediately usable in `POST /simulate`).
```json
{
  "id": "hurricane_triple_glazed_24mm",
  "category": "glass_facades",
  "name": "Hurricane Triple-Glazed Impact Unit (24 mm)",
  "onset_kpa": 5.5,
  "ultimate_kpa": 8.0,
  "coastal_rated": true,
  "cost_index_usd_m2": 320.0
}
```
*Returns `422` if attempting to overwrite a built-in material or if `onset_kpa > ultimate_kpa`.*

---

## 4. Simulation History & Saved Scenarios

### `GET /history`
Lists persisted simulation runs (paginated, newest first).  
**Query Params:** `limit` (1–200, default 50), `offset` (default 0), `search`, `tag`, `min_score`, `max_score`.

### `POST /history` (`201 Created`)
Executes and persists a simulation run.
```json
{
  "name": "Mitigated Coastal Variant",
  "tags": ["coastal", "mitigated"],
  "is_baseline": false,
  "simulation": { "building": {}, "wind": { "speed_m_s": 44, "direction_deg": 45 } }
}
```

### `GET /history/{run_id}` / `DELETE /history/{run_id}`
Fetch full stored simulation (`request`, `summary`, `result`) or delete it.

### `GET /scenarios`
Lists built-in and user-created scenario presets. Optional query: `category`.

### `POST /scenarios` (`201 Created`)
Saves a reusable scenario preset:
```json
{
  "name": "Custom Arabian Sea Test",
  "description": "High wind coastal envelope check",
  "category": "custom",
  "request": { "building": {}, "wind": { "speed_m_s": 48, "direction_deg": 30 } }
}
```

### `GET /scenarios/{scenario_id}` / `PUT /scenarios/{scenario_id}` / `DELETE /scenarios/{scenario_id}`
Read, update, or delete a scenario (`400` if attempting to edit/delete a built-in scenario).

### `POST /scenarios/{scenario_id}/run`
Runs a saved scenario (`?save=true` by default) and returns `{ "scenario": ..., "result": ..., "run_id": ... }`.

---

## 5. Baseline vs. Modified Design Comparisons

### `POST /compare`
Compares a `baseline` against a single `modified` target or multiple `variants`. Each target (`DesignTarget`) specifies **exactly one** of `simulation` (inline), `run_id` (from history), or `scenario_id` (from scenarios), plus an optional `label`.

```json
{
  "baseline": { "label": "Baseline", "scenario_id": "scenario-mumbai-cyclone-baseline" },
  "modified": { "label": "Mitigated", "simulation": { "building": { "corner_chamfer": 2, "stilt_height": 3 } } },
  "include_full_results": false
}
```

**Response (`200 OK`):**
```json
{
  "baseline_label": "Baseline",
  "baseline_metrics": { "resilience_score": 0.0, "peak_roof_suction_kpa": 4.2, "...": "..." },
  "comparisons": [
    {
      "label": "Mitigated",
      "verdict": "improved",
      "baseline_metrics": {},
      "modified_metrics": {},
      "deltas": {
        "resilience_score": { "absolute": 45.0, "percent": null },
        "peak_roof_suction_kpa": { "absolute": -1.4, "percent": -33.33 },
        "surge_base_shear_kn": { "absolute": -210.5, "percent": -82.1 },
        "combined_overturning_kn_m": { "absolute": -620.0, "percent": -28.4 }
      },
      "improvements": ["..."],
      "regressions": []
    }
  ],
  "ranking": [
    { "rank": 1, "label": "Mitigated", "resilience_score": 45.0, "combined_overturning_kn_m": 1560.0 }
  ],
  "recommended_design": "Mitigated"
}
```

---

## 6. Report Data Management

### `POST /reports` (`201 Created`)
Generates and persists a structured engineering report from **exactly one** of `run_id`, inline `simulation`, or `comparison`.
```json
{
  "title": "Coastal Tower Wind & Surge Screening",
  "project_name": "MDP Coastal Resilience",
  "author": "Helium / Codex Team",
  "notes": "45-degree oblique cyclone case.",
  "tags": ["coastal", "baseline"],
  "run_id": "sim-abc123def456"
}
```

### `GET /reports`
Lists saved reports (filterable by `project_name`, `tag`, `search`).

### `GET /reports/{report_id}` / `PATCH /reports/{report_id}` / `DELETE /reports/{report_id}`
Retrieve full report, update metadata (`title`, `notes`, `tags`, `status`: `"draft" | "reviewed" | "final"`), or delete.

### `GET /reports/{report_id}/export?format=json|markdown|csv`
Exports the report as JSON, downloadable Markdown (`.md`), or CSV table (`.csv`).

---

## 7. TypeScript Contract Notes for Helium (Frontend)

- Existing `frontend/lib/model.ts` calls `POST /simulate` without `wind.direction_deg` or `surge.direction_deg`. This continues to work identically (`direction_deg` defaults to `0.0`).
- To enable live 360-degree wind direction in the frontend later, pass `wind.direction_deg: hazard.angle` and `surge.direction_deg: hazard.angle` in `requestFor(...)`.
- Client-side `estimated_surge_moment_kn_m` can be replaced with server-authoritative `result.surge.overturning.total_overturning_moment_kn_m`, `result.wind.overturning.total_overturning_moment_kn_m`, and `result.risk.overturning.combined_moment_kn_m`.
