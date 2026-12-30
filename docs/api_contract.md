# MDP Backend API Contract (v2.0.0)

This document publishes the stable HTTP/JSON contract for the MDP Wind & Coastal Surge Engineering API.
Machine-readable OpenAPI 3.1 specification: [`docs/openapi.json`](./openapi.json) (and live at `GET /openapi.json` / `GET /docs`).

---

## 1. Compatibility & Versioning Guarantees

- **Frontend / Legacy Endpoints (`GET /health`, `POST /simulate`):** Strictly backward-compatible with `frontend/lib/model.ts`. Existing request bodies work unmodified; new request fields are optional with physically sound defaults, and new response fields are strictly additive.
- **Versioned v1 Namespace (`/api/v1/*`):** Stable surface for history persistence, 360-degree wind sweeps, material database CRUD, multi-design comparisons, and engineering reports.
- **Units:** All inputs and outputs use strict SI engineering units: length (`m`), wind/surge speed (`m/s`), azimuth (`deg`, `0..360`, where `0 deg` = `+x`, `90 deg` = `+y`), pressure (`kPa`), force (`kN`), moment (`kN*m`), time (`s`), cost (`USD`).
- **Error Format:** Validation errors return HTTP `422` (FastAPI/Pydantic standard); missing resources return HTTP `404` with `{"detail": "..."}`.

---

### Deployment profiles

The table below describes the private service. In both profiles `GET /api/v1/meta` returns `history_enabled`, `max_compare_candidates` (`10` private, `4` public demo) and the available routes. Probe capabilities before showing save, load or pin limits.

The stateless demo exposes health, metadata, material reads, both simulation paths, sweep, inline comparison and inline reports. It rejects saved IDs and explicit persistence. Comparison accepts two to four inline parametric designs and steps of at least 45°. Public sweeps require a parametric design and a step of at least 15°. The demo omits saved reports, history, custom material registration and interactive API docs.

POST bodies are capped at 2,000,000 bytes, including streamed bodies. Mesh files may contain up to 1,400,000 decoded bytes, 5,000 triangles and closed, finite geometry spanning 1–500 m per axis. Use metres and Z up. Requests over the body limit return 413. Invalid geometry or unsupported combinations return 422. Gateway throttling returns 429. Busy demo workers return 503 with Retry-After. Solver expiry returns 504. See [deployment](deployment.md) for limits.

## 2. Endpoint Summary

| Method | Path | Purpose | Persistence |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe (`{"status": "ok"}`) | Read-only |
| `GET` | `/api/v1/meta` | API version, supported standards, active solver engines, endpoint list | Read-only |
| `POST` | `/simulate` | Legacy/frontend-compatible single-direction wind + surge simulation | Opt-in (`save_history=true`) |
| `POST` | `/api/v1/simulate` | Versioned simulation returning full wind, surge, overturning moments, risk, and `simulation_id` | Private parametric designs persist by default (`save_history=false` to skip) |
| `POST` | `/api/v1/wind/sweep` | 360-degree directional wind polar envelope and critical azimuth identification | Ephemeral |
| `GET` | `/api/v1/simulations` | Paginated & filterable simulation history (`terrain`, `breached`, `min_score`, `max_score`, `label`, `limit`, `offset`) | Read-only |
| `GET` | `/api/v1/simulations/{simulation_id}` | Full stored simulation request, summary, and result payload | Read-only |
| `DELETE` | `/api/v1/simulations/{simulation_id}` | Delete a stored simulation record | Mutating |
| `GET` | `/api/v1/materials` | List material catalog (`?category=glass_facades\|roof_panels\|structural_systems`) | Read-only |
| `GET` | `/api/v1/materials/{category}/{material_id}` | Retrieve single material specification | Read-only |
| `POST` | `/api/v1/materials` | Register a validated custom project material (`201 Created`) | Runtime DB |
| `POST` | `/api/v1/compare` | Rank 2–10 inline design candidates or saved `simulation_ids` with deltas vs baseline | Ephemeral |
| `GET` | `/api/v1/reports/{simulation_id}` | Export engineering report (`?format=json\|markdown\|csv`) for a saved simulation | Read-only |
| `POST` | `/api/v1/reports` | Generate engineering report (`json\|markdown\|csv`) directly from an inline simulation request | Optional |

---

## 3. Core Request & Response Contracts

### 3.1 `POST /simulate` & `POST /api/v1/simulate`

**Request Schema:**
```json
{
  "label": "Arabian Sea Coastal Prototype",
  "save_history": true,
  "building": {
    "width": 20.0,
    "depth": 16.0,
    "height": 12.0,
    "corner_chamfer": 2.0,
    "taper_ratio": 0.25,
    "roof_pitch": 30.0,
    "roof_type": "hip",
    "stilt_height": 3.0,
    "stilt_shape": "circular",
    "stilt_count": 4,
    "dead_load_kpa": 8.0
  },
  "wind": {
    "speed_m_s": 44.0,
    "terrain": "coastal",
    "angle_deg": 45.0,
    "standard": "is875",
    "risk_category": "general_50yr",
    "cyclonic_importance": "general_structures",
    "topography_factor": 1.0
  },
  "surge": {
    "depth_m": 2.5,
    "froude": 0.7,
    "angle_deg": null,
    "shear_capacity_kn": 600.0,
    "moment_capacity_kn_m": 4500.0,
    "include_breaking_wave": false,
    "include_debris": false
  },
  "materials": {
    "glass": "cyclone_laminated_igu_12mm_plus",
    "roof": "standing_seam_cyclone_clips"
  }
}
```
The demo never persists a simulation. Mesh uploads are ephemeral in both profiles. An explicit request to save one returns 422. Reports flag `design_basis.mesh_uploaded` and omit the source file. Keep the original mesh separately for reproduction.

*Alternative geometry:* Provide `"mesh": {"format": "stl"|"obj", "data_base64": "..."}` instead of `"building"` (mutually exclusive).

**Response Schema (Key Fields):**
- `simulation_id` (`string`, present when persisted), `created_at` (`ISO-8601 UTC`)
- `wind`:
  - `grid_shape` (`[48, 32, 32]`), `vectors` (`[[x, y, z, u, v, w], ...]` in world coordinates)
  - `angle_deg`, `standard`, `breached`, `peak_suction_kpa`, `peak_pressure_kpa`
  - `surfaces`: `[{"zone", "point_m", "cp", "pressure_kpa"}]` (negative = outward suction)
  - `global_load_model` identifies the external load method. The current value is `external_mwfrs_centroid_v1`. Older reports without a marker use the legacy method.
  - `drag_force_kn`, `crosswind_force_kn`, `uplift_force_kn`, `base_shear_kn`
  - `overturning_moment_kn_m`, `torsional_moment_kn_m`, `moment_lever_arm_m`
  - `force_vector_kn` (`[Fx, Fy, Fz]`), `moment_vector_kn_m` (`[Mx, My, Mz]`)
  - `solver_diagnostics`: `{"method", "iterations", "initial_residual", "final_residual", "relative_residual", "max_divergence_1_s", "converged"}`
- `surge`:
  - `angle_deg`, `approach_speed_m_s`, `projected_width_m`, `projected_depth_m`
  - `hydrodynamic_base_shear_kn`, `hydrodynamic_legs_kn`, `hydrodynamic_wall_kn`, `hydrostatic_kn`
  - `breaking_wave_kn`, `debris_impact_kn`, `buoyancy_kn`
  - `base_shear_kn`, `total_extreme_base_shear_kn`, `overturning_moment_kn_m`, `moment_lever_arm_m`
  - `force_vector_kn`, `moment_vector_kn_m`
  - `grid`: `{"x_m", "y_m", "angle_deg", "elapsed_s", "depth_m", "max_depth_m", "solver_diagnostics"}`
  - Grid diagnostics include `initial_volume_m3`, `final_volume_m3`, `net_boundary_inflow_m3` (positive inward) and dimensionless `mass_balance_error`. The legacy `mass_ratio` omits boundary flow.
- `risk`:
  - `resilience_score` (`0..100`), `risk_rating` (`low|moderate|high|critical`)
  - `critical_zones`, `surge_assessed`, `moment_assessed`, `warnings`, `recommendations`
  - `overturning_safety_factor` in the summary is null when dead load is absent or overturning demand is zero.
  - `structural_summary`: `wind_base_shear_kn`, `surge_base_shear_kn`, `combined_base_shear_kn`, `wind_overturning_moment_kn_m`, `surge_overturning_moment_kn_m`, `combined_overturning_moment_kn_m`, `restoring_moment_kn_m`, `overturning_safety_factor`, `combined_uplift_and_buoyancy_kn`

---

### 3.2 `POST /api/v1/wind/sweep`
Accepts `building` (or `mesh`), `wind`, `materials`, and `step_deg` (`5..90`, default `45`). Returns directional polar metrics (`directions[]`) and critical azimuths (`critical_angle_suction_deg`, `critical_angle_shear_deg`, `critical_angle_moment_deg`, `max_suction_kpa`, `max_base_shear_kn`, `max_overturning_moment_kn_m`, `any_breach`).

### 3.3 `POST /api/v1/compare`
Accepts either `candidates` (`2..10` named `{name, building, materials}` objects) **or** `simulation_ids` (`2..10` saved IDs), plus shared `wind`, `surge`, and optional `include_360_sweep`. Returns `baseline`, `recommended`, `hazard`, and `rankings[]` sorted by resilience score, breach avoidance, combined overturning moment, and peak suction, each with `deltas_vs_baseline` and `estimated_envelope_cost_usd`.

### 3.4 `GET /api/v1/reports/{simulation_id}` & `POST /api/v1/reports`
Supports `format=json` (`application/json`), `format=markdown` (`text/markdown`), and `format=csv` (`text/csv`).
