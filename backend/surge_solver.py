"""Coastal storm-surge shallow-water solver (SSP-RK2 + Kurganov-Petrova) and structural surge loading."""

import numpy as np
from pydantic import Field

from .codes import CODES, PHYS, factor
from .geometry import Inputs, rotate_mesh_z, solid_grid

SURGE = CODES["storm_surge"]
G = PHYS["gravity_m_s2"]
RHO = PHYS["seawater_density_kg_m3"]
GAMMA_W_KN = PHYS["seawater_specific_weight_kN_m3"]

H_DRY = 1e-4
H_EPS = 1e-2  # Kurganov-Petrova velocity desingularization scale (m)


class Surge(Inputs):
    depth_m: float = Field(0, ge=0, le=30)
    froude: float = Field(SURGE["velocity_froude_coeff_default"], ge=0.5, le=1.5)
    angle_deg: float | None = Field(None, ge=-360.0, le=360.0)
    shear_capacity_kn: float | None = Field(None, gt=0)
    moment_capacity_kn_m: float | None = Field(None, gt=0)
    include_breaking_wave: bool = False
    include_debris: bool = False


def _velocity(h, momentum):
    wet = h > H_DRY
    denom = np.sqrt(h**4 + np.maximum(h**4, H_EPS**4))
    return np.where(wet, np.sqrt(2.0) * h * momentum / denom, 0.0)


def _flux(q, axis):
    wet = q[..., 0] > H_DRY
    h = np.where(wet, q[..., 0], 0.0)
    velocity = _velocity(h, q[..., axis + 1])
    flux = np.where(wet[..., None], q * velocity[..., None], 0.0)
    flux[..., axis + 1] += 0.5 * G * h**2
    return flux, np.abs(velocity) + np.sqrt(G * h)


def _divergence(q, solid, axis, inlet):
    """Rusanov finite-volume flux divergence with non-aliased solid wall reflections."""
    state = np.moveaxis(q, axis, 0)
    wall = np.moveaxis(solid, axis, 0)
    left0 = np.concatenate((state[:1], state))
    right0 = np.concatenate((state, state[-1:]))
    if axis == 0:
        left0[0] = inlet
    else:
        left0[0, :, 2] *= -1
        right0[-1, :, 2] *= -1
    left, right = left0.copy(), right0.copy()
    left[1:][wall] = right0[1:][wall]
    left[1:, :, axis + 1][wall] *= -1
    right[:-1][wall] = left0[:-1][wall]
    right[:-1, :, axis + 1][wall] *= -1
    fl, sl = _flux(left, axis)
    fr, sr = _flux(right, axis)
    flux = (fl + fr - np.maximum(sl, sr)[..., None] * (right - left)) / 2.0
    # Signed inflow through the outer faces, per metre of orthogonal width.
    net_in = np.sum(flux[0, :, 0] - flux[-1, :, 0])
    return np.moveaxis(np.diff(flux, axis=0), 0, axis), float(net_in)


def shallow_water(mesh, building, surge: Surge, angle_deg: float = 0.0):
    """2D shallow-water run-up solver using 2nd-order SSP-RK2 (Heun) and Kurganov-Petrova desingularization."""
    depth = max(float(surge.depth_m), 0.0)
    local_mesh = rotate_mesh_z(mesh, -angle_deg)
    eff_depth = max(float(local_mesh.extents[0]), 1e-6)
    eff_width = max(float(local_mesh.extents[1]), 1e-6)
    dx, dy = max(eff_depth / 10.0, 1e-6), max(eff_width / 10.0, 1e-6)
    x, y = (np.arange(40) - 17.5) * dx, (np.arange(30) - 14.5) * dy
    base = building.stilt_height
    level = base + min(depth - base, building.height) / 2.0 if depth > base else depth / 2.0
    solid = (solid_grid(local_mesh, x, y, np.array([level]))[..., 0]
             if depth > H_DRY else np.zeros((40, 30), bool))
    speed = surge.froude * np.sqrt(G * depth)
    inlet = np.array([depth, depth * speed, 0.0])
    state = np.broadcast_to(inlet, (*solid.shape, 3)).copy()
    state[solid] = 0.0

    initial_volume = float(np.sum(state[..., 0])) * dx * dy
    elapsed = 0.0
    steps = 0
    min_dt = float("inf")
    max_fr_local = 0.0
    stable = True
    inlet_rate = (speed + np.sqrt(G * depth)) / dx

    net_inflow = 0.0

    def rhs(q):
        div_x, flux_x = _divergence(q, solid, 0, inlet)
        div_y, flux_y = _divergence(q, solid, 1, inlet)
        return -(div_x / dx + div_y / dy), flux_x * dy + flux_y * dx

    if depth > H_DRY:
        for _ in range(40):
            h = np.where(state[..., 0] > H_DRY, state[..., 0], 0.0)
            wave = np.sqrt(G * h)
            u = np.abs(_velocity(h, state[..., 1]))
            v = np.abs(_velocity(h, state[..., 2]))
            vel_mag = np.hypot(u, v)
            wet = h > H_DRY
            if np.any(wet):
                max_fr_local = max(max_fr_local, float(np.max(vel_mag[wet] / np.maximum(wave[wet], 1e-6))))
            max_rate = float(max(np.max(u + wave) / dx + np.max(v + wave) / dy, inlet_rate))
            if not np.isfinite(max_rate) or max_rate <= 0.0:
                stable = False
                break
            dt = 0.40 / max_rate
            min_dt = min(min_dt, dt)
            # 2nd-order SSP-RK2 (Heun) stage 1 & stage 2
            k1, in1 = rhs(state)
            stage1 = state + dt * k1
            stage1[solid | (stage1[..., 0] <= H_DRY)] = 0.0
            k2, in2 = rhs(stage1)
            next_state = 0.5 * (state + stage1 + dt * k2)
            if not np.isfinite(next_state).all():
                stable = False
                break
            next_state[solid | (next_state[..., 0] <= H_DRY)] = 0.0
            state = next_state
            net_inflow += 0.5 * dt * (in1 + in2)
            elapsed += dt
            steps += 1

    final_volume = float(np.sum(state[..., 0])) * dx * dy
    mass_ratio = final_volume / initial_volume if initial_volume > 1e-9 else 1.0
    return {
        "x_m": x.tolist(),
        "y_m": y.tolist(),
        "angle_deg": round(float(angle_deg) % 360.0, 2),
        "elapsed_s": float(elapsed),
        "depth_m": state[..., 0].tolist(),
        "max_depth_m": float(state[..., 0].max()),
        "solver_diagnostics": {
            "method": "ssp_rk2_rusanov_kp",
            "steps": steps,
            "min_dt_s": 0.0 if not np.isfinite(min_dt) else round(float(min_dt), 6),
            "max_froude_local": round(float(max_fr_local), 4),
            "initial_volume_m3": initial_volume,
            "final_volume_m3": final_volume,
            "net_boundary_inflow_m3": net_inflow,
            "mass_balance_error": abs(final_volume - initial_volume - net_inflow) / max(initial_volume, 1e-9),
            "mass_ratio": round(float(mass_ratio), 4),
            "stable": bool(stable),
        },
    }


def solve_surge(mesh, building, surge: Surge, wind_angle_deg: float = 0.0):
    """Compute storm-surge shallow-water run-up, forces (kN), buoyancy (kN), and overturning moment (kN*m)."""
    angle = float(surge.angle_deg if surge.angle_deg is not None else wind_angle_deg) % 360.0
    grid = shallow_water(mesh, building, surge, angle_deg=angle)

    depth = max(float(surge.depth_m), 0.0)
    speed = surge.froude * np.sqrt(G * depth)
    local_mesh = rotate_mesh_z(mesh, -angle)
    eff_width = max(float(local_mesh.extents[1]), 1e-6)
    eff_depth = max(float(local_mesh.extents[0]), 1e-6)

    cd = SURGE["hydrodynamic_drag_coeff_cdw"]
    cdb = SURGE["breaking_wave_coeff_cdb"]
    stilt_shape = getattr(building, "stilt_shape", "square")
    stilt_count = getattr(building, "stilt_count", 4)
    col_cd = cd["circular_column"] if stilt_shape == "circular" else cd["square_column"]
    col_cdb = cdb["circular_column"] if stilt_shape == "circular" else cdb["square_column"]

    legs = min(depth, building.stilt_height)
    wall = max(0.0, min(depth - legs, building.height))

    # Apply building corner-chamfer surge mitigation ONLY to the superstructure wall, not the stilt columns.
    wall_mitigation = factor(building, "surge")
    drag_legs_kn = 0.5 * RHO * speed**2 * (stilt_count * building.column_width * legs * col_cd) / 1000.0
    drag_wall_kn = 0.5 * RHO * speed**2 * (eff_width * wall * cd["solid_wall_max"] * wall_mitigation) / 1000.0
    drag_kn = drag_legs_kn + drag_wall_kn

    # Exact hydrostatic lateral force and centroid lever arm on submerged vertical wall from z=legs to z=legs+wall.
    static_kn = RHO * G * eff_width * wall * (depth - legs - wall / 2.0) / 1000.0 if wall > 0.0 else 0.0
    if wall > 0.0:
        d_bot = depth - legs
        d_top = depth - legs - wall
        # Centroid height of trapezoid (p_bot at z=legs, p_top at z=legs+wall) above grade z=0:
        z_hs = legs + (wall / 3.0) * (d_bot + 2.0 * d_top) / max(d_bot + d_top, 1e-9)
    else:
        z_hs = 0.0

    # Breaking wave slam force (ASCE 7 Eq. 5.4-4 / FEMA P-55): Hb = 0.78 * ds
    hb = SURGE["breaking_wave_height_ratio_Hb_over_ds"] * depth
    bw_legs_kn = 0.5 * GAMMA_W_KN * col_cdb * (stilt_count * building.column_width) * (hb**2) if legs > 0.0 else 0.0
    bw_wall_kn = 0.5 * GAMMA_W_KN * cdb["square_column"] * eff_width * (hb**2) * wall_mitigation if wall > 0.0 else 0.0
    breaking_wave_kn = bw_legs_kn + bw_wall_kn

    # Floating waterborne debris impact (FEMA P-55 / ASCE 7): F = pi * m * v / (2 * dt)
    deb = SURGE["debris_impact"]
    debris_kn = (np.pi * deb["standard_mass_kg"] * speed / (2.0 * deb["impact_duration_s"])) / 1000.0 if depth > H_DRY else 0.0

    # Vertical buoyancy uplift (kN) on submerged displaced volume.
    if stilt_shape == "circular":
        col_area = np.pi * (building.column_width / 2.0) ** 2
    else:
        col_area = building.column_width ** 2
    sub_vol_legs = stilt_count * col_area * legs
    chamfer_area = 2.0 * (building.corner_chamfer ** 2)
    base_plan_area = max(0.0, building.width * building.depth - chamfer_area)
    sub_vol_wall = base_plan_area * wall
    buoyancy_kn = GAMMA_W_KN * (sub_vol_legs + sub_vol_wall)

    # Active base shear and overturning moment about grade z = 0.
    base_shear_kn = drag_kn + static_kn
    z_legs = legs / 2.0
    z_wall = legs + wall / 2.0
    moment_kn_m = drag_legs_kn * z_legs + drag_wall_kn * z_wall + static_kn * z_hs

    if surge.include_breaking_wave:
        base_shear_kn += breaking_wave_kn
        moment_kn_m += breaking_wave_kn * depth
    if surge.include_debris:
        base_shear_kn += debris_kn
        moment_kn_m += debris_kn * depth

    lever_arm_m = moment_kn_m / base_shear_kn if base_shear_kn > 1e-9 else 0.0
    rad = np.radians(angle)
    force_vec = [base_shear_kn * float(np.cos(rad)), base_shear_kn * float(np.sin(rad)), buoyancy_kn]
    # Horizontal force along (cos, sin) at lever arm z produces moment (r x F) = (-z*Fy, +z*Fx, 0).
    moment_vec = [-moment_kn_m * float(np.sin(rad)), moment_kn_m * float(np.cos(rad)), 0.0]

    return {
        "grid": grid,
        "angle_deg": round(angle, 2),
        "approach_speed_m_s": float(speed),
        "hydrodynamic_base_shear_kn": float(drag_kn),
        "hydrodynamic_legs_kn": round(float(drag_legs_kn), 3),
        "hydrodynamic_wall_kn": round(float(drag_wall_kn), 3),
        "hydrostatic_kn": float(static_kn),
        "breaking_wave_kn": round(float(breaking_wave_kn), 3),
        "debris_impact_kn": round(float(debris_kn), 3),
        "buoyancy_kn": round(float(buoyancy_kn), 3),
        "base_shear_kn": float(base_shear_kn),
        "total_extreme_base_shear_kn": round(float(drag_kn + static_kn + breaking_wave_kn + debris_kn), 3),
        "overturning_moment_kn_m": round(float(moment_kn_m), 3),
        "moment_lever_arm_m": round(float(lever_arm_m), 3),
        "force_vector_kn": [round(float(v), 3) for v in force_vec],
        "moment_vector_kn_m": [round(float(v), 3) for v in moment_vec],
        "projected_width_m": round(eff_width, 3),
        "projected_depth_m": round(eff_depth, 3),
    }
