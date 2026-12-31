# Galeform integration review

**Decision** — Hold release for independent review. The intended use is an educational demonstration of simplified loads. An engineer must independently evaluate site conditions, load combinations, assemblies and foundations before using any results in a design.

## Scope and provenance

The comparison point is the ChatGPT audit of `61244c5` on 30 December 2026. The repository did not identify individual Antigravity authors by name. The following Git branches were reviewed by content.

| Git tip | Disposition |
| --- | --- |
| `main` · `1beb4db` → `d09807c` | Preserve the project description and dataset; integrate pinned comparison variants while keeping the hardened stateless demo `Dockerfile` and `backend/demo.py` (rejecting the unauthenticated full-API alias). |
| `codex/wind-surge-backend` · `61244c5` | Baseline for the audit. |
| `feat/mdp-backend-physics-apis` · `1f0057a` | Directional solvers, reports, materials, SQLite and comparison APIs. |
| `feat/mdp-frontend-3d-viz` · `65489d6` → `02a4f39` | Contains the backend tip. Integrated the light workbench, runtime proxy and capability-bounded pinned comparisons while preserving demo restrictions and fixed legend. |
| `deploy/galeform-demo` · `46ce543` → `03a3b78` | Reconciled onto the restricted stateless demo profile (`backend.demo:app`); hold public rollout until this integration is merged. |
| `copilot/simulate-winds-weather-patterns` · `9c4565d` | Separate Windform prototype in PR #1. Excluded from this release. |

## Findings and changes

| Finding | Result and remaining limitation |
| --- | --- |
| Direction previously changed only the scene | Both solvers rotate into a local flow frame. A null surge angle follows wind. Independent azimuth is included in simulations, saved designs, comparisons and reports. |
| Global resultants used the worst local envelope | Integrate signed external face pressures separately from breach and cladding peaks. The approximate centroid method remains sensitive to roof zoning and mesh tessellation. |
| Reported water volume ratio ignored external flux | Integrate signed open-boundary inflow at each of the two RK stages. The residual includes dry-cell clipping. The flat bed, short run and coarse columns restrict interpretation. |
| Changing colour bounds obscured comparisons | The same ±5 kPa range applies to all designs. Colours saturate outside it. The report gives numeric peaks by zone. The rendering interpolates sparse points. |
| Generic capacities could be interpreted as safety ratings | UI and reports flag the limitations. The score is 100 times the nonnegative unused margin of the worst checked demand ratio. Unspecified capacities remain unassessed. A high score cannot establish safety. |
| A two-route demo could not serve the new workspace | Deploy the restricted API with capability discovery (`history_enabled`, `max_compare_candidates`). Disable public saves and custom material writes. Bound pinned comparisons to the active profile cap (up to 4 designs in demo, 10 private). Refuse imported-geometry history and comparison instead of substituting a previously selected parametric design. |
| Stale results and malformed uploads | Display results only for the current request. Validate geometry before WebGL parsing. Report mesh use without storing raw bytes. |
| Test fixtures cleared the configured history database | Isolate backend and CI history in memory. Keep the private API on loopback. |

## Reproducible checks

From the repository root, activate the environment from [backend setup](../backend/README.md). Limit OpenBLAS and OpenMP to one thread before importing NumPy.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m pytest -q backend/tests
python -m backend.benchmark > benchmark.json
```

The [recorded run](benchmark-windows.json) used Python 3.13.17 on Windows AMD64. It measures one fixed 20 × 16 × 12 m coastal case at 44 m/s. It excludes mesh creation, HTTP, queueing and browser rendering. The p95 is the 29th smallest of 30 measurements after one warm-up. The thresholds below are project acceptance criteria.

| Check | Target | Observed |
| --- | --- | --- |
| Open-terrain dynamic pressure at 10 m | Within 0.5% at 100, 150, 200, 250, 280 and 300 km/h | All six passed after removing the configured corner and design factors |
| Uniform inward 2 kPa on a 20 × 12 m wall | 480 kN and 2,880 kN·m within 1% | 480 kN and 2,880 kN·m |
| Direction | 0° equals 360°, square prism cardinal magnitudes within 0.1% | Passed |
| Hydrostatic force, drag, base shear | Within 0.5% at 2 m depth, Froude 0.7, 20 m width | 402.210, 394.166 and 796.376 kN |
| Surge overturning | Within 1% of 662.31 kN·m | 662.306 kN·m |
| Water balance | Error below 1% of initial volume and finite nonnegative depth | Below 10⁻¹² at 0°. Also passed at 35°, 90° and 225° |
| Wind runtime | p95 below 2 s | 0.118 s |
| Flow correction | Relative residual below 0.001 and max divergence below 0.01/s | 0.000098 and 0.001098/s before wake adjustment |

The dynamic pressure reference uses ½ρV² with ρ = 1.20 kg/m³. With ρ = 1,025 kg/m³ for water, the simplified hydrostatic and drag forces act at one third and one half of the incident depth respectively. These arithmetic checks cannot validate the chosen coefficients. See NASA Glenn on [pressure integration](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/aerodynamic-force/) and [dynamic pressure](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/bernoullis-equation/).

## Coefficient register

Treat every multiplier in [building_codes.json](../config/building_codes.json) under `mitigation_multipliers` as a project assumption without independently verified experimental provenance. Values below follow the array order in that file.

| Input | Drag | Uplift | Corner suction | Wall surge drag |
| --- | --- | --- | --- | --- |
| Chamfer / width at 0, 5, 10, 15% | 1, .85, .75, .70 | 1, .95, .90, .88 | 1, .88, .80, .72 | 1, .92, .85, .75 |
| Taper at 0, 25, 45% | 1, .88, .78 | 1, .94, .88 | 1, .90, .82 | Unused |
| Flat, parapet | 1, 1.04 | 1, .85 | 1, .78 | Unused |
| Gable at 15°, 30°, 45° | 1.03, 1.08, 1.18 | .85, .68, .60 | .82, .65, .58 | Unused |
| Hip at 30° | .96 | .55 | .58 | Unused |
| Ground, square stilts, circular stilts | 1, .95, .92 | 1, 1.08, 1.06 | Unused | Calculated separately |

Chamfer and taper use clamped linear interpolation. The product in `factor()` has a floor of .35. Above 10° the pitched pressure table replaces generic roof factors. The hip adjustments use .58/.65 for corner suction and .55/.68 for uplift. The taper vortex column and stilt hydrostatic and surge entries are unused. Column drag uses exposed area and its own drag coefficients. The illustrative wake deficit uses .55. A configured .80 corner factor checks implementation only. It cannot establish a 20% field reduction.

## Open release gates

1. **External validation** — obtain matched wind-tunnel geometry, terrain and pressure taps. Compare mean absolute Cp error against 0.15. No matching measurements were supplied.
2. **Refinement** — compare at least three resolutions at fixed geometry and physical time. Require under 5% change between the final two levels. Wind loading uses separate surface quadrature, so refining the flow field alone cannot demonstrate convergence of forces. Resolve thin stilts explicitly.
3. **Product** — complete a keyboard, contrast and screen-reader audit against WCAG 2.2 AA. Surface picking, detailed assembly verification and site-specific topography remain outside the tested interface.
4. **Release** — review the exact commit’s automated results, operational limits and limitations with the independent reviewer. Record approval and a rollback target before any publication. No production or professional-use approval is implied.
