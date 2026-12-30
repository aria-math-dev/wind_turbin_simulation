# Engineering & Computational Assumptions (`feature/neon-backend`)

This document details the physical models, numerical methods, sign conventions, and engineering assumptions implemented in the MDP wind and coastal storm-surge backend.

---

## 1. Coordinate System & 360-Degree Wind Direction Convention

- **World Frame:** Right-handed Cartesian coordinates $(x, y, z)$ in metres with plan centered at $(0, 0)$ and grade at $z = 0$.
  - `building.depth` ($D$) spans $x \in [-D/2, +D/2]$.
  - `building.width` ($B$) spans $y \in [-B/2, +B/2]$.
  - `building.stilt_height` spans $z \in [0, h_{\text{stilt}}]$; superstructure eaves sit at $z = h_{\text{stilt}} + h_{\text{building}}$.
- **360° Direction Angle ($\theta$):** Counter-clockwise angle in degrees from $+x$:
  - $\theta = 0^\circ$: wind/surge flows along $+x$ (approaching from $-x$).
  - $\theta = 90^\circ$: wind/surge flows along $+y$ (approaching from $-y$).
  - $\theta = 180^\circ$: flows along $-x$; $\theta = 270^\circ$: flows along $-y$.
  - Unit flow vector: $\hat{d} = (\cos\theta, \sin\theta, 0)$; cross-flow unit vector: $\hat{t} = (-\sin\theta, \cos\theta, 0)$.
- **Wind-Aligned Frame Transformation:** For arbitrary $\theta \in [0^\circ, 360^\circ)$, the 3D mesh is rotated by $-\theta$ about the $z$-axis so the oncoming flow always aligns with $+x'$. This avoids oblique boundary stair-stepping, preserves exact wake alignment, and guarantees rotational invariance on symmetric structures. Sampled grid coordinates and velocity vectors are rotated back by $+\theta$ into world coordinates.
- **Projected Plan Dimensions:** Effective cross-wind breadth $B_{\text{eff}}(\theta) = B|\cos\theta| + D|\sin\theta|$ and along-wind depth $L_{\text{eff}}(\theta) = D|\cos\theta| + B|\sin\theta|$ govern edge strip width $a$, leeward wall $C_p(L_{\text{eff}}/B_{\text{eff}})$, and storm-surge projected width.
- **Pitched Roof Directional Transition:** When wind has a significant component normal to the gable ridge ($|\cos\theta| \ge 0.35$), pitched-roof $C_p$ tables (`IS 875 Table 6` / `ASCE 7`) apply. For ridge-parallel winds ($|\cos\theta| < 0.35$), roof zones transition to flat-roof distance-from-windward-edge suction zones.

---

## 2. Aerodynamic Pressures & Overturning Moment Integration

- **Wind Profile & Design Pressure:** Continuous power-law 3-second gust profile $V(z) = V_{\text{ref}} (\text{clip}(z, z_{\min}, z_g) / 10)^\alpha$ with IS 875 Part 3 dynamic pressure $p_z = 0.6 V(z)^2$ (Pa) and cyclonic small-area adjustment $\max(0.70, K_d K_a K_c) = 0.90$.
- **Internal Pressure & Breach Envelope:** Enclosed buildings use $C_{pi} = \pm 0.20$. If any active windward face exceeds the selected glazing `ultimate_kpa`, internal pressure shifts to $C_{pi} = +0.70$ (dominant opening breach) and the post-breach suction envelope is retained alongside the initiating windward pressure.
- **Sign Convention:** Positive $p > 0$ acts inward ($-\vec{n}$); negative $p < 0$ acts outward as suction ($+\vec{n}$).
- **Overturning Moment Integration:** For each active mesh triangle $f$ with centroid $\vec{r}_f$, area $A_f$, outward unit normal $\vec{n}_f$, and net pressure $p_f$ (kPa):
  $$\vec{F}_f = -p_f A_f \vec{n}_f \quad [\text{kN}], \qquad \vec{M}_{\text{wind}} = \sum_f \vec{r}_f \times \vec{F}_f \quad [\text{kN}\cdot\text{m}]$$
  Along-wind overturning moment is $M_{\text{along}} = \vec{M}_{\text{wind}} \cdot \hat{t} = -M_x \sin\theta + M_y \cos\theta$, and effective center-of-pressure height is $z_{\text{cp}} = |M_{\text{along}}| / |F_{\text{along}}|$.

---

## 3. Storm-Surge Hydrostatics, Hydrodynamics, Wave Slam & Overturning

- **Hydrodynamic Drag:** Decomposed into 4 stilt supports ($C_{d,w} = 2.0$ square, $1.2$ circular) acting at $z = h_{\text{legs}}/2$, and solid superstructure wall ($C_{d,w} = 2.0$) acting at $z = h_{\text{stilt}} + h_{\text{wall}}/2$, scaled by chamfer surge mitigation multiplier.
- **Exact Hydrostatic Force & Moment:** Integrated analytically over the submerged wall span $[h_1, h_2] = [h_{\text{legs}}, h_{\text{legs}} + h_{\text{wall}}]$:
  $$F_{\text{hs}} = \gamma_w B_{\text{eff}} (h_2 - h_1)\left(d_s - h_1 - \frac{h_2 - h_1}{2}\right), \qquad M_{\text{hs}} = \gamma_w B_{\text{eff}} \left[\frac{d_s}{2}(h_2^2 - h_1^2) - \frac{1}{3}(h_2^3 - h_1^3)\right]$$
  For a ground-bearing wall ($h_1 = 0, h_2 = d_s$), this reduces identically to $F_{\text{hs}} = \frac{1}{2}\gamma_w d_s^2 B_{\text{eff}}$ and $M_{\text{hs}} = \frac{1}{6}\gamma_w d_s^3 B_{\text{eff}}$.
- **Breaking Wave Slam & Debris Impact (FEMA P-55 / ASCE 7 Ch. 5):** Reported alongside base shear without altering the backward-compatible `base_shear_kn = drag + static` metric:
  - $H_b = 0.78 d_s$, $F_{\text{bw}} = \frac{1}{2}\gamma_w C_{db} B_{\text{proj}} H_b^2$ acting at $z = d_s$.
  - $F_{\text{deb}} = \frac{\pi m_d v_w}{2 \Delta t}$ with $m_d = 450\text{ kg}, \Delta t = 0.03\text{ s}$.
  - Buoyancy uplift $F_b = \gamma_w V_{\text{sub}}$.
- **Combined Overturning Stability:** Wind and surge overturning moment vectors are summed vectorially in global $(M_x, M_y)$ coordinates, properly capturing aligned vs. oblique vs. opposing wind/surge directions. Indicative restoring moment is estimated from structural + roof dead weight: $M_{\text{restoring}} = W_{\text{dead}} \cdot \frac{\min(B, D)}{2}$.

---

## 4. Numerical Solvers & Verification

- **3D Wind Potential Solver (`jacobi_pcg`):** Solves the discrete Neumann-blocked Poisson equation on a $48 \times 32 \times 32$ staggered grid using Jacobi-preconditioned Conjugate Gradient (`scipy.sparse.linalg.cg`) with zero-mean fluid source projection and gauge anchoring until relative $L_2$ residual $\le 10^{-5}$ (default). Reports exact iteration count, residual reduction, interior divergence, and global inlet-outlet mass flux balance error.
- **2D Shallow-Water Surge Solver (`hll_ssp_rk2`):** Solves the 2D Saint-Venant equations on a $40 \times 30$ grid using the positivity-preserving Harten-Lax-van Leer (HLL) approximate Riemann solver with reflecting solid-wall ghost cells and 2nd-order Strong Stability Preserving Runge-Kutta (SSP-RK2 / Heun) time integration at $\text{CFL} = 0.42$.
- **Engineering V&V Benchmarks (`GET /benchmarks`):** 10 automated checks (`BM-01`–`BM-10`) continuously verify velocity profiles, enclosed/breached roof suction, 360° rotational invariance, FEMA P-55 hydrostatic force & moment, chamfer mitigation, stilt elevation, RB-SOR convergence, and shallow-water run-up bounds.

---

## 5. Scope & Screening Limitations

- This backend provides rapid conceptual/screening-level computational engineering estimates for scenario comparison and design iteration.
- Coarse Cartesian grids cannot resolve sharp vortex shedding, dynamic aeroelasticity, soil-structure interaction, or scour.
- Results do **not** replace wind-tunnel testing, full RANS/LES CFD, or stamped structural engineering calculations for code compliance.
