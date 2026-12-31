# Wind & Coastal Storm-Surge Building Simulation

[![Standards: IS 875 | ASCE 7-22 | FEMA P-55](https://img.shields.io/badge/Standards-IS%20875%20%7C%20ASCE%207--22%20%7C%20FEMA%20P--55-0369a1)](#reference-standards)
[![Config Schema: 1.0.0](https://img.shields.io/badge/Config%20Schema-1.0.0-15803d)](config/building_codes.json)
[![Units: SI](https://img.shields.io/badge/Units-SI%20%28kPa%20%7C%20kN%20%7C%20m%2Fs%29-475569)](#units--conventions)

A physics specification, machine-readable building-code dataset, and simulation workspace for evaluating **cyclonic wind loads**, **envelope suction failure**, **coastal storm-surge forces**, and **aerodynamic mitigation strategies** in architectural building design.

Grounded in **IS 875 (Part 3):2015**, **ASCE 7-22**, and **FEMA P-55**, this repository provides the shared engineering foundation for simulating how building geometry, glazing, roofing systems, and elevated foundations perform under severe coastal weather events.

---

## Table of Contents

- [Overview](#overview)
- [Repository Structure](#repository-structure)
- [Physics & Engineering Scope](#physics--engineering-scope)
- [Configuration Schema (`config/building_codes.json`)](#configuration-schema-configbuilding_codesjson)
- [Quick Start](#quick-start)
- [Active Development Branches](#active-development-branches)
- [Reference Standards](#reference-standards)
- [Engineering Disclaimer](#engineering-disclaimer)

---

## Overview

Severe coastal storms and cyclones combine high-velocity boundary-layer winds, intense local suction vortices at roof and wall corners, glazing-breach internal pressurization, and lateral storm-surge loading. This repository formalizes those coupled effects into:

1. **A Unified Physics Specification** ([`docs/physics_spec.md`](docs/physics_spec.md)) covering boundary-layer wind profiles, dynamic pressures, external/internal pressure coefficients, component failure thresholds, storm-surge forces, and geometric mitigation multipliers.
2. **A Structured Code Dataset** ([`config/building_codes.json`](config/building_codes.json)) encoding SI-unit constants, terrain tables, pressure coefficients, material capacities, and mitigation factors (`schema_version: 1.0.0`) so simulation engines and UIs stay consistent with a single source of truth.

---

## Repository Structure

Galeform integrates the FastAPI solver, Next.js workspace and a stateless demonstration service.

```text
wind_turbin_simulation/
├── backend/                 # Simulation, screening, reports and tests
├── frontend/                # 3D studio and Playwright tests
├── compose.yaml             # Loopback-only demo gateway
├── deploy/                  # Gateway routing and request limits
├── README.md
├── config/
│   └── building_codes.json   # Machine-readable IS 875 / ASCE 7-22 / FEMA P-55 parameters (v1.0.0)
└── docs/
    └── physics_spec.md       # Full structural wind & coastal storm-surge physics specification
```

---

## Physics & Engineering Scope

All equations, tables, and assumptions are documented in [`docs/physics_spec.md`](docs/physics_spec.md) and parameterized in [`config/building_codes.json`](config/building_codes.json):

### 1. Boundary-Layer Wind Speed Profiles
- **IS 875 (Part 3):2015** design 3-second gust model: $V_z = V_b \, k_1 \, k_2(z) \, k_3 \, k_4$ across Indian coastal and inland basic wind speed zones (`33`, `39`, `44`, and `50 m/s`), risk factors ($k_1$), terrain height factors ($k_2$), topography ($k_3$), and cyclonic importance ($k_4$).
- **Unified Power-Law & Logarithmic Profiles** aligned with **ASCE 7-22** across three terrain classes:

| Terrain Class | IS 875 Category | ASCE 7 Exposure | Roughness $z_0$ (m) | Power Exponent $\alpha$ | Gradient Height $z_g$ (m) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Coastal** | Category 1 | Exposure D | `0.005` | `0.087` | `213.4` |
| **Open** | Category 2 | Exposure C | `0.020` | `0.105` | `274.3` |
| **Urban** | Category 4 | Exposure B | `0.700` | `0.143` | `365.8` |

### 2. Dynamic Pressure & Pressure Coefficients ($C_p$)
- Dynamic wind pressure $q_z = \frac{1}{2}\rho_a V(z)^2$ with both standard air density (`1.225 kg/m³`, ASCE 7) and tropical/Indian standard air density (`1.20 kg/m³`, IS 875).
- Main Wind Force Resisting System (MWFRS) and local Components & Cladding (C&C) pressure coefficients for:
  - Windward, side, leeward ($L/B$-dependent), and high-suction corner walls (Zone 5).
  - Flat roofs (Zones 1, 1', 2, and 3 corner vortices up to $C_{p,\text{local}} = -2.80$).
  - Pitched gable/hip roofs from `0°` to `60°`.
- **Internal Pressure & Glazing Breach Modeling**: Tracks enclosed ($C_{pi} = \pm 0.20$ / $GC_{pi} = \pm 0.18$) vs. breached dominant-opening states ($C_{pi} = \pm 0.70$ / $GC_{pi} = \pm 0.55$) when windward glazing fails.

### 3. Envelope Suction Failure Thresholds
Serviceability onset and ultimate failure capacities (kPa) for envelope assemblies:
- **Glass Facades** (all trigger internal pressure breach upon failure):
  - `annealed_6mm` (`1.5 / 2.2 kPa`)
  - `tempered_curtain_wall_8_10mm` (`2.5 / 3.8 kPa`)
  - `cyclone_laminated_igu_12mm_plus` (`4.0 / 6.0 kPa`)
- **Roof Panels**:
  - `tiles_unclipped` (`1.0 / 1.4 kPa`)
  - `corrugated_metal_standard_screws` (`1.2 / 2.0 kPa`)
  - `tiles_mechanically_fastened` (`2.2 / 2.8 kPa`)
  - `standing_seam_cyclone_clips` (`2.5 / 3.8 kPa`)
  - `rcc_slab_cast_in_situ` (`6.5 / 9.5 kPa`, typical dead load `3.75 kPa`)

### 4. Coastal Storm-Surge Column & Wall Forces
Formulated for seawater ($\rho_w = 1025\text{ kg/m}^3$, $\gamma_w = 10.055\text{ kN/m}^3$):
- Unbalanced **hydrostatic lateral pressure** and **vertical buoyancy uplift**.
- **Hydrodynamic drag** parameterized via Froude surge velocity $v_w = \alpha_v \sqrt{g \, d_s}$ (default $\alpha_v = 0.70$, range `0.5–1.5`).
- **Breaking wave slam** ($H_b = 0.78 \, d_s$) on circular piles and square columns.
- **Waterborne debris impact** (`450 kg` standard debris mass, `0.03 s` impact duration).

### 5. Aerodynamic & Coastal Mitigation Multipliers
Dimensionless load-reduction factors relative to a sharp-edged, flat-roof, ground-bearing baseline (subject to a combined floor of `0.35`):

| Feature | Best-Performing Option | Along-Wind Drag | Roof Uplift | Corner Suction | Surge Force |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Corner Chamfering** | `15%` chamfer / rounded | `0.70` | `0.88` | `0.72` | `0.75` |
| **Building Tapering** | Aggressive taper ($\tau = 0.45$) | `0.78` | `0.88` | `0.82` | `1.00` |
| **Roof Geometry** | Hip roof (`30°`) | `0.96` | `0.55` | `0.58` | `1.00` |
| **Elevated Stilts** | Circular RCC stilts ($h_{\text{stilt}} \ge d_s$) | `0.92` | `1.06` | `1.00` | `0.18` *(hydrostatic = `0.0`)* |

---

## Configuration Schema (`config/building_codes.json`)

| Top-Level Key | Description |
| :--- | :--- |
| `schema_version` | Semantic version of the parameter schema (`"1.0.0"`) |
| `standards` | Referenced engineering codes (`IS 875 (Part 3):2015`, `ASCE 7-22`, `FEMA P-55`) |
| `units` | Canonical SI unit definitions for every physical dimension |
| `physical_constants` | Air/seawater density, gravity, von Kármán constant, reference height, SI pressure coefficients |
| `wind_codes` | IS 875 basic wind speed zones and factors (`k1`–`k4`, `kd`, `ka`, `kc`) and ASCE 7-22 coefficients |
| `terrain_profiles` | `coastal`, `open`, and `urban` boundary-layer parameters and IS 875 `k2` lookup tables |
| `pressure_coefficients_cp` | Sign convention, edge-zone rules, internal pressure (`Cpi`/`GCpi`), wall, flat-roof, and pitched-roof `Cp` tables |
| `failure_thresholds_kpa` | Onset and ultimate suction thresholds for glass facades and roof assemblies |
| `storm_surge` | Froude velocity parameters, drag/wave coefficients, debris impact defaults, and lever-arm ratios |
| `mitigation_multipliers` | Multiplicative reduction tables for chamfering, tapering, roof geometry, and elevated stilts |

### Units & Conventions
- **Units:** `m`, `m/s`, `kg/m³`, `m/s²`, `kPa` (pressures/thresholds), `kN` (forces), `kN·m` (moments), `deg`, `kg`, `s`.
- **Pressure Sign Convention:** Positive (`+`) indicates inward pressure toward the surface; negative (`-`) indicates outward suction.

---

## Quick Start

For the stateless educational demo, run `docker compose up --build --wait` from the repository root and visit [Galeform](http://127.0.0.1:8080). Stop it with `docker compose down`.

For local history, run the [private API](backend/README.md) and [frontend](frontend/README.md) on the same machine. Keep the private API on loopback. It has no authentication.

If hosting the Next.js frontend separately (for example on Vercel with root directory `frontend`), configure `SIMULATION_API_URL` at runtime to point only at the restricted `backend.demo:app` container behind a rate-limiting HTTPS gateway (never `backend.main:app`). See the [integration review and benchmark evidence](docs/integration-review.md), [API contract](docs/api_contract.md) and [deployment runbook](docs/deployment.md).

To inspect the underlying data directly, clone the project and use the configuration example below.

```bash
git clone https://github.com/aria-math-dev/wind_turbin_simulation.git
cd wind_turbin_simulation
```

Example reading parameters in Python:

```python
import json
from pathlib import Path

codes = json.loads(Path("config/building_codes.json").read_text(encoding="utf-8"))

vb_mumbai = codes["wind_codes"]["is875_part3"]["basic_wind_speeds_m_s"]["mumbai_konkan_coast"]
coastal = codes["terrain_profiles"]["coastal"]
hip_30 = codes["mitigation_multipliers"]["roof_geometry"]["hip_30deg"]

print(f"Mumbai Vb: {vb_mumbai} m/s | Coastal alpha: {coastal['power_law_exponent_alpha']} | Hip 30° uplift multiplier: {hip_30['uplift']}")
```

---

## Active Development Branches

The integration branch combines the following work. The separate Windform prototype stays independent.

| Branch | Status | Summary |
| :--- | :--- | :--- |
| `codex/integration` | Review | Integrated API, UI, benchmark harness and deployment checks. |
| `feat/mdp-backend-physics-apis` | Included | Directional solvers, history, comparisons and reporting. |
| `feat/mdp-frontend-3d-viz` | Included | 3D studio, uploads, pinned comparisons, runtime API proxy and reports. |
| `deploy/galeform-demo` | Included | Base for the restricted demo service. |
| `codex/wind-surge-backend` | Feature branch | Python 3.11 **FastAPI** screening API (`POST /simulate`, `GET /health`) with 3D wind-field solver, shallow-water storm-surge grid, STL/OBJ mesh upload support, risk scoring, and `pytest` CI workflow. See `backend/README.md` on that branch to run locally. |
| `copilot/simulate-winds-weather-patterns` | Draft PR #1 | Lightweight zero-dependency browser prototype (**Windform**) for exploring simplified wind-field scenarios and conceptual building-massing forces. |

---

## Reference Standards

- **IS 875 (Part 3):2015** — *Design Loads (Other than Earthquake) for Buildings and Structures: Wind Loads* (Bureau of Indian Standards).
- **ASCE/SEI 7-22** — *Minimum Design Loads and Associated Criteria for Buildings and Other Structures*.
- **FEMA P-55** — *Coastal Construction Manual: Principles and Practices of Planning, Siting, Designing, Constructing, and Maintaining Residential Buildings in Coastal Areas*.

---

## Engineering Disclaimer

The specifications, parameter tables, and associated simulation prototypes in this repository are intended for **conceptual architectural exploration, screening comparisons, and educational use**. They do not replace full computational fluid dynamics (CFD), boundary-layer wind-tunnel testing, site-specific geotechnical/hydrodynamic studies, or structural certification by a licensed wind and coastal engineer.
