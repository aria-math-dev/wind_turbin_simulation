# MDP Computational Assumptions, Numerical Methods & Verification Benchmarks

This document records the engineering assumptions, numerical solver improvements, and automated verification benchmarks governing the MDP wind and coastal storm-surge backend.

---

## 1. Coordinate System & Sign Conventions

- **World Frame:** Right-handed Cartesian $(x, y, z)$ with grade at $z = 0$, plan centered at $(0, 0)$, building `depth` along $x$, `width` along $y$, and `height` from base/stilt-top to eaves along $+z$.
- **360-Degree Wind & Surge Azimuth ($\theta \in [0^\circ, 360^\circ)$):**
  - Approach direction unit vector: $\hat{d} = (\cos\theta, \sin\theta, 0)$.
  - $\theta = 0^\circ$: flow moves along $+x$ (impinges on the $x = -D/2$ face).
  - $\theta = 90^\circ$: flow moves along $+y$ (impinges on the $y = -B/2$ face).
  - Solvers transform the 3D mesh into wind-aligned coordinates $(x', y', z)$ via $R_z(-\theta)$, evaluate flow and pressure zones, and rotate world positions, velocity vectors, 3D force vectors, and 3D moment vectors back via $R_z(+\theta)$.
- **Surface Pressure Sign Convention:**
  - Positive ($+p$, $+C_p$): inward pressure acting along $-\hat{n}$.
  - Negative ($-p$, $-C_p$): outward suction acting along $+\hat{n}$.
  - Triangle force contribution: $\vec{f}_k = -p_k \, A_k \, \hat{n}_k$ (kN).
  - Overturning moment about grade origin: $\vec{M} = \sum_k \vec{r}_k \times \vec{f}_k$ (kN·m), with resultant overturning moment $M_{\text{ot}} = \sqrt{M_x^2 + M_y^2}$ and torsional yaw moment $M_z$.

---

## 2. Wind Physics Assumptions

1. **Boundary-Layer Profile $V(z)$:**
   - **IS 875 (Part 3):2015 (default):** $V(z) = V_b \, k_1 \, k_3 \, k_4 \, k_{2,\text{base}}(10\text{ m}) \, (z_{\text{eff}}/10)^\alpha$, with $k_{2,\text{base}}(10\text{ m}) = \{1.05\text{ coastal}, 1.00\text{ open}, 0.80\text{ urban}\}$, ensuring physically consistent terrain ordering (`coastal > open > urban`) at all elevations.
   - **ASCE 7-22 (`standard="asce7"`):** $K_z = 2.01 (\max(z, z_{\min,K}) / z_g)^{2/\hat{\alpha}}$, $q_z = 0.613 \, K_z \, K_{zt} \, K_e \, V^2$.
2. **External Mitigation vs Internal Pressure Isolation:**
   - Aerodynamic shaping multipliers (`corner_chamfer`, `taper_ratio`, `roof_geometry`, `stilts`) scale **only** external pressure coefficients $C_{pe}$, never internal pressure $C_{pi}$ ($\pm 0.20$ enclosed / $+0.70$ breached under IS 875; $\pm 0.18$ / $+0.55$ under ASCE 7).
   - For pitched roofs ($\theta_{\text{roof}} > 10^\circ$), `pitched_roof_by_angle_deg` already accounts for gable pitch reductions; the solver suppresses `roof_geometry` in `factor()` to prevent double-counting pitch mitigation.
   - Both inward (`cp_pos * mult + cpi`) and outward suction (`cp_neg * mult - cpi`) envelopes are evaluated on pitched windward slopes.
3. **Global Force Integration Area Factor:**
   - Local checks use cladding coefficients, the larger absolute signed envelope and breach pressure. Global resultants use an independent signed external case. The centroid of each active triangle contributes −p A n and r × (−p A n) about the origin at grade. Walls and flat roofs use the configured MWFRS values. Pitched roofs above 10° use the lower windward branch and the leeward value. IS-mode global pressure uses the configured large-area assumption of 0.80. Internal pressure, corners and breach peaks are excluded from this resultant. This approximation is unsuitable for connection design or a code compliance check.
4. **Potential Flow + Wake Deficit (`48 x 32 x 32`):**
   - Jacobi-preconditioned conjugate gradients solve the flow correction. The convergence flag requires relative residual below 0.001 and maximum divergence below 0.01 per second, measured before applying the illustrative wake deficit. Sparse velocity samples drive the visualisation independently of the coefficient-based load calculation.

---

## 3. Storm-Surge Physics & Numerical Assumptions

1. **2D Shallow-Water Run-Up Solver (`40 x 30`):**
   - Upgraded from 1st-order forward Euler to **2nd-order SSP-RK2 (Heun)** time integration with Rusanov numerical fluxes.
   - Uses **Kurganov-Petrova velocity desingularization** ($\epsilon = 10^{-2}\text{ m}$, $H_{\text{dry}} = 10^{-4}\text{ m}$) to eliminate wet/dry `hu / h` velocity blowups while remaining exact for $h \ge 1\text{ cm}$.
   - Includes explicit inlet boundary wave speed in the 2D CFL condition (`CFL = 0.40`) and non-aliased solid wall reflections.
2. **Structural Storm-Surge Load Decomposition:**
   - Uses incident stillwater depth $d_s$ and Froude-scaled velocity $v_w = \alpha_v \sqrt{g d_s}$ (avoiding double-counting transient run-up spikes).
   - Superstructure corner-chamfer surge mitigation applies only to the solid wall term, not unchamfered stilt columns.
   - Hydrostatic wall load integrates exact trapezoidal pressure distribution across submerged wall height `[stilt_height, min(depth, stilt_height + height)]`, with exact centroid lever arm $z_{\text{hs}}$.
   - Breaking wave slam ($F_{\text{bw}}$, ASCE 7 Eq. 5.4-4 / FEMA P-55), floating debris impact ($F_{\text{deb}}$, $m_d = 450\text{ kg}, \Delta t = 0.03\text{ s}$), and vertical buoyancy ($F_b = \gamma_w V_{\text{sub}}$) are always computed and reported; `include_breaking_wave` and `include_debris` control whether they are added into design `base_shear_kn` and `overturning_moment_kn_m`.
3. **Combined 3D Structural Moments:**
   - Wind and surge forces and moments are combined as 3D world-frame vectors: $\vec{F}_{\text{comb}} = \vec{F}_w + \vec{F}_s$ and $\vec{M}_{\text{comb}} = \vec{M}_w + \vec{M}_s$.
   - When `building.dead_load_kpa` is supplied, gravity restoring moment $M_R = \max(0, W_{\text{dead}} - F_{U,\text{wind}} - F_b) \cdot \frac{\min(B, D)}{2}$ yields `overturning_safety_factor`.

---

## 4. Verification & Performance Benchmarks

| Benchmark | Target / Analytical Reference | Verification Test |
| :--- | :--- | :--- |
| Full 3D wind flow + surface solve runtime | `< 2.0 s` (typical `< 0.35 s`) | `test_wind.py::test_full_grid_runtime_sor_convergence_and_wake` |
| Jacobi-PCG relative residual & divergence | `< 1e-3` relative residual, `< 1e-2 s^-1` max divergence (`converged = True`) | `test_wind.py::test_full_grid_runtime_sor_convergence_and_wake` |
| Terrain boundary-layer ordering | `coastal (1.05) > open (1.00) > urban (0.80)` | `test_wind.py::test_terrain_ordering_is875_and_asce7` |
| Open-terrain flat roof corner suction ($V=40\text{ m/s}$) | `3.0 * 0.6 * 40^2 * 0.9 / 1000 = 2.592 kPa` | `test_wind.py::test_breach_and_pressure_units` |
| 360-degree square prism rotational symmetry | Equal suction, shear, moment at `0/90/180/270 deg` within `0.1%` | `test_wind.py::test_360_degree_rotational_symmetry_and_directionality` |
| Surge analytical drag + hydrostatic + moment ($d_s=2\text{ m}$) | Exact match to $\frac{1}{2}\rho C_d B d_s v_w^2$, $\frac{1}{2}\rho g B d_s^2$, and lever arms $d_s/2, d_s/3$ | `test_surge.py::test_surge_analytical_forces_and_overturning_moment` |
| Circular vs square stilt hydrodynamic drag ratio | Exact `1.2 / 2.0 = 0.60` | `test_surge.py::test_circular_vs_square_stilts_and_unmitigated_leg_drag` |
| Extreme SSP-RK2 wet/dry stability | Finite, non-negative depths at $d_s \in [10^{-10}, 30]\text{ m}$, $\alpha_v = 1.5$, $500\text{ m}\times 1\text{ m}$ | `test_surge.py::test_ssp_rk2_extreme_numerical_stability` |

---

## 5. Known Scope Limitations

- Screening-level engineering model; does not replace boundary-layer wind-tunnel testing, full RANS/LES CFD, nonlinear structural FEA, soil-structure interaction, or stamped code calculations.
- Imported STL/OBJ meshes use bounding-box dimensions and unmitigated reference $C_p$ coefficients for load checks, while using the actual 3D mesh for flow obstruction and area/moment integration.
- Simulation history uses local SQLite (`backend/data/simulations.db` or `MDP_DB_PATH`), suited for single-node engineering workstations and CI; multi-replica production deployments should swap `SimulationStore` to PostgreSQL.
