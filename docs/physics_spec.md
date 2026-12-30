# Structural Wind & Coastal Storm-Surge Physics Specification

Reference standards: **IS 875 (Part 3):2015** (Indian coastal / Arabian Sea cyclones), **ASCE 7-22** (Minimum Design Loads), and **FEMA P-55** (Coastal Construction Manual). All quantities are in SI units unless noted (`kPa` for pressures/thresholds, `kN` for structural forces).

---

## 1. Boundary-Layer Wind Speed Profile $V(z)$

### 1.1 IS 875 (Part 3):2015 (Indian Coastal & Arabian Sea Cyclones)
Design 3-second gust wind speed at elevation $z$ (m):
$$V_z = V_b \, k_1 \, k_2(z) \, k_3 \, k_4$$
- $V_b$: Basic wind speed (50-year return period, 3-s gust at $z = 10\text{ m}$, Terrain Category 2). Arabian Sea / Indian coastal zones: $50\text{ m/s}$ (Gujarat / Saurashtra & East Coast cyclone belt), $44\text{ m/s}$ (Mumbai / Konkan), $39\text{ m/s}$ (Goa / Karnataka / Kerala).
- $k_1$: Probability / risk factor ($1.00$ for 50-year design life; $1.07\text{–}1.08$ for 100-year critical structures in $44\text{–}50\text{ m/s}$ zones).
- $k_2(z)$: Terrain roughness & height factor (Terrain Categories 1–4; constant below $z_{\min} = 10\text{ m}$).
- $k_3$: Topography factor ($1.00$ for flat terrain; up to $1.36$ on escarpments/hills).
- $k_4$: Cyclonic importance factor within $60\text{ km}$ of coast ($1.30$ post-cyclone critical, $1.15$ industrial, $1.00$ general).

### 1.2 Power-Law & Logarithmic Profile (IS 875 / ASCE 7-22 Unified Model)
For continuous simulation across **coastal** (IS Cat. 1 / ASCE Exp. D), **open** (IS Cat. 2 / ASCE Exp. C), and **urban** (IS Cat. 4 / ASCE Exp. B) terrain:
$$V(z) = V_{\text{ref}} \left( \frac{z_{\text{eff}}}{z_{\text{ref}}} \right)^{\alpha}, \qquad z_{\text{eff}} = \min\!\big(\max(z, z_{\min}),\, z_g\big)$$
where $z_{\text{ref}} = 10\text{ m}$, $\alpha = 1/\hat{\alpha}$ is the 3-second gust power-law exponent, and $z_g$ is the gradient height.

| Terrain Class | IS 875 Cat. | ASCE 7 Exp. | $z_0$ (m) | Gust $\hat{\alpha}$ | Power $\alpha$ | $z_{\min}$ (m) | $z_g$ (m) | $k_{2,\text{base}}(10\text{ m})$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Coastal** (open sea / shoreline) | Cat. 1 | Exp. D | $0.005$ | $11.5$ | $0.087$ | $2.1$ | $213.4$ | $1.05$ |
| **Open** (scattered obstructions) | Cat. 2 | Exp. C | $0.020$ | $9.5$ | $0.105$ | $4.6$ | $274.3$ | $1.00$ |
| **Urban** (dense high-rise / city) | Cat. 4 | Exp. B | $0.700$ | $7.0$ | $0.143$ | $9.1$ | $365.8$ | $0.80$ |

Equivalent ASCE 7 velocity pressure exposure coefficient ($z \le z_g$):
$$K_z = 2.01 \left( \frac{\max(z, z_{\min,K})}{z_g} \right)^{2/\hat{\alpha}}$$
Mean hourly wind profile (logarithmic boundary layer, $\kappa = 0.40$):
$$U(z) = \frac{u_*}{\kappa} \ln\!\left( \frac{z}{z_0} \right), \qquad V_{\text{3s}}(z) \approx G_u \, U(z)$$

---

## 2. Dynamic Wind Pressure $q_z$

Fundamental Bernoulli dynamic pressure (Pa and kPa):
$$q_z = \frac{1}{2} \rho_a V(z)^2 \quad [\text{Pa}], \qquad q_{z,\text{kPa}} = \frac{q_z}{1000}$$
- Standard air density: $\rho_a = 1.225\text{ kg/m}^3$ (ASCE 7: $\frac{1}{2}\rho_a = 0.613\text{ N}\cdot\text{s}^2/\text{m}^4$).
- Tropical/Indian standard (IS 875 Part 3): $\rho_a = 1.20\text{ kg/m}^3 \implies p_z = 0.6 \, V_z^2$ (Pa).

Code-adjusted design wind pressure:
- **IS 875 (Part 3):2015**:
  $$p_d = \max\!\left(K_d \, K_a \, K_c \, p_z,\; 0.70 \, p_z\right)$$
  with $K_d = 1.00$ in cyclonic regions ($0.90$ non-cyclonic rectangular buildings), $K_a \in [0.80, 1.00]$ (tributary area factor), $K_c = 0.90$ (combination factor).
- **ASCE 7-22**:
  $$q_{z,\text{ASCE}} = 0.613 \, K_z \, K_{zt} \, K_e \, V^2 \quad [\text{Pa}]$$
  with directionality factor $K_d = 0.85$ applied in the design pressure equation:
  $$p_{\text{net}} = K_d \Big[ q \, G \, C_{pe} - q_h \, (GC_{pi}) \Big]$$
  where gust-effect factor $G = 0.85$ (rigid structures). Under IS 875, $p_{\text{net}} = (C_{pe} - C_{pi}) \, p_d$.

---

## 3. External Pressure Coefficients ($C_p$)

Sign convention: **positive ($+$)** acts **inward** toward the surface; **negative ($-$)** acts **outward (suction)**.

### 3.1 Walls & Corners (MWFRS & Local Cladding)
Edge/corner strip width: $a = \max\!\big(\min(0.1 B,\, 0.4 h),\, 0.04 B,\, 0.9\text{ m}\big)$.

| Surface Zone | $C_{pe}$ (MWFRS) | Local / Cladding $C_{p,\text{local}}$ | Notes |
| :--- | :---: | :---: | :--- |
| Windward wall | $+0.80$ | $+0.90$ | Evaluated using $q_z$ |
| Side walls (interior) | $-0.70$ | $-0.90$ | Evaluated at mean roof height $q_h$ |
| Leeward wall ($L/B \le 1$) | $-0.50$ | $-0.70$ | Evaluated at $q_h$ |
| Leeward wall ($L/B = 2$) | $-0.30$ | $-0.50$ | Linear interpolation for $1 < L/B < 4$ |
| Leeward wall ($L/B \ge 4$) | $-0.20$ | $-0.40$ | Long plan aspect ratio |
| Wall corner strip (Zone 5, low-rise $h \le 18\text{ m}$) | — | $-1.40$ | Peak separation vortex suction |
| Wall corner strip (Zone 5, high-rise $h > 18\text{ m}$) | — | $-2.00$ | Elevated corner cladding suction |

### 3.2 Flat Roofs ($\theta \le 10^\circ$, evaluated at $q_h$)
| Roof Zone | Distance from Windward Edge | MWFRS $C_{pe}$ | Local / C&C $C_{p,\text{local}}$ |
| :--- | :--- | :---: | :---: |
| Windward edge / separation (Zone 2) | $0 \to 0.5 h$ (edge strip width $a$) | $-1.00$ | $-1.80$ |
| Interior field (Zone 1) | $0.5 h \to 1.0 h$ | $-0.80$ | $-1.00$ |
| Leeward field (Zone 1') | $> 1.0 h$ | $-0.40$ | $-0.70$ |
| Roof corners (Zone 3, $a \times a$) | Corner vortex zone | $-1.40$ | $-2.80$ |

### 3.3 Pitched Roofs (Gable / Hip, Wind Normal to Ridge)
| Pitch Angle $\theta$ | Windward Slope $C_{pe}$ (min / max) | Leeward Slope $C_{pe}$ | Corner / Ridge Local $C_{p,\text{local}}$ |
| :---: | :---: | :---: | :---: |
| $0^\circ$ (Flat) | $-1.00$ / $-0.80$ | $-0.50$ | $-2.80$ |
| $10^\circ$ | $-0.90$ / $-0.70$ | $-0.50$ | $-2.40$ |
| $15^\circ$ | $-0.70$ / $-0.50$ | $-0.50$ | $-2.20$ |
| $20^\circ$ | $-0.40$ / $-0.20$ | $-0.60$ | $-2.00$ |
| $30^\circ$ | $-0.20$ / $+0.20$ | $-0.60$ | $-1.70$ |
| $45^\circ$ | $+0.30$ / $+0.40$ | $-0.60$ | $-1.50$ |
| $60^\circ$ | $+0.60$ / $+0.70$ | $-0.60$ | $-1.40$ |

### 3.4 Internal Pressure Coefficients ($C_{pi}$ / $GC_{pi}$)
- Enclosed building (low permeability $< 5\%$): $C_{pi} = \pm 0.20$ (IS 875) / $GC_{pi} = \pm 0.18$ (ASCE 7).
- Partially enclosed / dominant opening (post-glazing breach): $C_{pi} = \pm 0.70$ (IS 875) / $GC_{pi} = \pm 0.55$ (ASCE 7).
- **Breach amplification**: Windward glass failure shifts $C_{pi} \to +0.70$, increasing net outward roof suction to $p_{\text{roof}} = (C_{pe,\text{roof}} - 0.70)\, p_d$.

---

## 4. Suction Failure Thresholds (kPa)

Failure occurs when net differential pressure magnitude $|\Delta p|$ (suction or inward overload) exceeds the component threshold:

| Component | Construction Type | Serviceability / Onset (kPa) | Ultimate Failure (kPa) |
| :--- | :--- | :---: | :---: |
| **Glass Facade** | Standard annealed single-pane ($6\text{ mm}$) | $1.50$ | $2.20$ |
| **Glass Facade** | Tempered / toughened curtain wall ($8\text{–}10\text{ mm}$) | $2.50$ | $3.80$ |
| **Glass Facade** | Cyclone-rated laminated IGU ($\ge 12\text{ mm}$ SGP/PVB) | $4.00$ | $6.00$ |
| **Roof Panel** | Corrugated GI / light-gauge metal (standard screws) | $1.20$ | $2.00$ |
| **Roof Panel** | Standing-seam metal panel (cyclone clips) | $2.50$ | $3.80$ |
| **Roof Panel** | Clay / concrete roof tiles (unclipped) | $1.00$ | $1.40$ |
| **Roof Panel** | Clay / concrete roof tiles (mechanically fastened) | $2.20$ | $2.80$ |
| **Roof Panel** | Cast-in-situ RCC slab (dead load $\approx 3.75\text{ kPa}$) | $6.50$ | $9.50$ |

---

## 5. Hydrostatic & Hydrodynamic Storm-Surge Column Forces

Seawater density $\rho_w = 1025\text{ kg/m}^3$, gravity $g = 9.81\text{ m/s}^2$, specific weight $\gamma_w = \rho_w g = 10.055\text{ kN/m}^3$. Let $d_s$ be stillwater surge depth above grade (m), $D$ be column diameter or projected width (m), and $b$ be solid wall width (m).

### 5.1 Hydrostatic Force & Buoyancy
- **Unbalanced lateral hydrostatic force** (enclosed ground wall retaining dry interior):
  $$F_{\text{hs}} = \frac{1}{2} \rho_w g \, d_s^2 \, b, \qquad z_{\text{hs}} = \frac{d_s}{3}, \qquad M_{\text{hs}} = \frac{1}{6} \rho_w g \, d_s^3 \, b$$
  *(For open free-standing columns/stilts equalized on all sides, net lateral $F_{\text{hs}} = 0$.)*
- **Vertical buoyancy uplift**:
  $$F_b = \rho_w g \, V_{\text{sub}}$$

### 5.2 Hydrodynamic Drag Force on Submerged Column
$$F_{\text{hd}} = \frac{1}{2} \rho_w \, C_{d,w} \, (D \, d_s) \, v_w^2, \qquad z_{\text{hd}} = \frac{d_s}{2}, \qquad M_{\text{hd}} = F_{\text{hd}} \frac{d_s}{2}$$
- Surge flow velocity parameterization: $v_w = \alpha_v \sqrt{g \, d_s}$, with $\alpha_v = 0.70$ (typical coastal surge; range $0.50\text{–}1.00$, up to $1.50$ for breaking bore).
- Hydrodynamic drag coefficient $C_{d,w}$: $1.20$ (circular column/pile), $2.00$ (square column), $1.25\text{–}2.00$ (solid wall depending on $b/d_s$).

### 5.3 Breaking Wave & Floating Debris Forces (ASCE 7 Ch. 5 / FEMA P-55)
- **Breaking wave slam on vertical column** ($H_b = 0.78 \, d_s$):
  $$F_{\text{bw}} = \frac{1}{2} \gamma_w \, C_{db} \, D \, H_b^2, \qquad z_{\text{bw}} = d_s$$
  with $C_{db} = 1.75$ (circular pile) or $2.25$ (square column).
- **Waterborne debris impact**:
  $$F_{\text{deb}} = \frac{\pi \, m_d \, v_w}{2 \, \Delta t}$$
  with standard debris mass $m_d = 450\text{ kg}$ and impact duration $\Delta t = 0.03\text{ s}$.

### 5.4 Combined Surge Base Shear & Moment (Per Column or Structure)
$$F_{\text{surge,col}} = F_{\text{hd}} + F_{\text{bw}}, \qquad F_{\text{surge,wall}} = F_{\text{hs}} + \frac{1}{2}\rho_w C_{d,\text{wall}} (b \, d_s) v_w^2 + F_{\text{bw,wall}}$$
$$M_{\text{surge}} = \sum_i F_i \, z_i$$

---

## 6. Aerodynamic & Coastal Mitigation Multipliers

Effective loads apply dimensionless multipliers to baseline rectangular flat-roof ground-bearing loads:
$$F_{D,\text{eff}} = F_{D,0} \, \max\!\left(m_{\min},\, \prod_i m_{D,i}\right), \qquad p_{U,\text{eff}} = p_{U,0} \, \max\!\left(m_{\min},\, \prod_i m_{U,i}\right)$$
with combined floor $m_{\min} = 0.35$ to prevent non-physical over-reduction.

| Mitigation Feature | Parameter / Regime | Along-Wind Drag $m_D$ | Roof Uplift $m_U$ | Corner Suction $m_C$ | Surge Force $m_S$ |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Corner Chamfering** | Sharp ($c/B = 0\%$) | $1.00$ | $1.00$ | $1.00$ | $1.00$ |
| **Corner Chamfering** | $c/B = 5\%$ | $0.85$ | $0.95$ | $0.88$ | $0.92$ |
| **Corner Chamfering** | $c/B = 10\%$ (optimal) | $0.75$ | $0.90$ | $0.80$ | $0.85$ |
| **Corner Chamfering** | $c/B = 15\%$ / Rounded | $0.70$ | $0.88$ | $0.72$ | $0.75$ |
| **Tapering** ($\tau = 1 - B_{\text{top}}/B_{\text{base}}$) | None ($\tau = 0.00$) | $1.00$ | $1.00$ | $1.00$ | $1.00$ |
| **Tapering** | Moderate ($\tau = 0.25$) | $0.88$ | $0.94$ | $0.90$ | $1.00$ |
| **Tapering** | Aggressive ($\tau = 0.45$) | $0.78$ | $0.88$ | $0.82$ | $1.00$ |
| **Roof Pitch** | Flat ($0^\circ$) | $1.00$ | $1.00$ | $1.00$ | $1.00$ |
| **Roof Pitch** | Flat + Parapet ($h_p/h \ge 0.05$) | $1.04$ | $0.85$ | $0.78$ | $1.00$ |
| **Roof Pitch** | Gable $15^\circ$ | $1.03$ | $0.85$ | $0.82$ | $1.00$ |
| **Roof Pitch** | Gable $30^\circ$ (aerodynamic optimum) | $1.08$ | $0.68$ | $0.65$ | $1.00$ |
| **Roof Pitch** | Gable $45^\circ$ | $1.18$ | $0.60$ | $0.58$ | $1.00$ |
| **Roof Pitch** | Hip $30^\circ$ (cyclone-resistant) | $0.96$ | $0.55$ | $0.58$ | $1.00$ |
| **Stilts / Elevated Open Base** | Square RCC stilts ($h_{\text{stilt}} \ge d_s$) | $0.95$ | $1.08$ | $1.00$ | $0.28$ |
| **Stilts / Elevated Open Base** | Circular RCC stilts ($h_{\text{stilt}} \ge d_s$) | $0.92$ | $1.06$ | $1.00$ | $0.18$ |

*Note on stilts:* Elevating the superstructure above $d_s$ eliminates lateral hydrostatic wall pressure ($m_{\text{hs}} = 0$) and cuts hydrodynamic surge force by $72\%\text{–}82\%$ (circular piles outperforming square columns), at the cost of a modest $6\%\text{–}8\%$ under-floor wind uplift penalty and increased effective roof elevation $h_{\text{eff}} = h_{\text{building}} + h_{\text{stilt}}$.

---

## 7. 360-Degree Azimuth Transformation, 3D Overturning Moments & Numerical Solvers

- **360-Degree Directional Frame:** Wind or surge approaching at azimuth $\theta \in [0^\circ, 360^\circ)$ moves along $\hat{d} = (\cos\theta, \sin\theta, 0)$. The 3D building mesh is transformed via $R_z(-\theta)$ into flow-aligned coordinates for flow/zone evaluation, while physical corner strips remain anchored in building plan coordinates; velocity, force, and moment vectors rotate back to world coordinates via $R_z(+\theta)$.
- **3D Wind Force & Overturning Moment Integration:** For each active mesh triangle $k$ (area $A_k$, outward normal $\hat{n}_k$, centroid $\vec{r}_k$, net pressure $p_k$ in kPa):
  $$\vec{f}_k = -p_k \, A_k \, \hat{n}_k \quad [\text{kN}], \qquad \vec{F}_w = \sum_k \vec{f}_k, \qquad \vec{M}_w = \sum_k \vec{r}_k \times \vec{f}_k \quad [\text{kN}\cdot\text{m}]$$
  Resultant horizontal base shear $V_w = \sqrt{F_{w,x}^2 + F_{w,y}^2}$, overturning moment $M_{\text{ot},w} = \sqrt{M_{w,x}^2 + M_{w,y}^2}$, and torsional yaw moment $M_{w,z}$.
- **Combined 3D Structural Vector Loads:** Wind and surge base shear and overturning moment vectors combine in world coordinates: $\vec{F}_{\text{comb}} = \vec{F}_w + \vec{F}_s$ and $\vec{M}_{\text{comb}} = \vec{M}_w + \vec{M}_s$.
- **Numerical Solver Formulations:**
  - *Wind Flow (`48 x 32 x 32`):* Sparse CSR Jacobi-Preconditioned Conjugate Gradient (`rtol = 1e-4`) with Dirichlet far-field gauge pins ($\phi = 0$ at inlet/outlet planes).
  - *Shallow-Water Surge (`40 x 30`):* 2nd-order SSP-RK2 (Heun) Rusanov finite-volume integration with Kurganov-Petrova wet/dry velocity desingularization ($\epsilon = 10^{-2}\text{ m}$).
