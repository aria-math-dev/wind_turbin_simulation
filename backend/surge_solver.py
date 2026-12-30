from time import perf_counter
from typing import Literal

import numpy as np
from pydantic import Field

from .codes import CODES, PHYS, factor
from .geometry import Inputs, rotate_mesh_z, solid_grid

SURGE = CODES["storm_surge"]
G = PHYS["gravity_m_s2"]
RHO = PHYS["seawater_density_kg_m3"]
GAMMA_W = RHO * G / 1000.0  # kN/m^3

H_DRY = 1e-4
CFL = 0.42


class Surge(Inputs):
    depth_m: float = Field(0, ge=0, le=30)
    froude: float = Field(SURGE["velocity_froude_coeff_default"], ge=0.5, le=1.5)
    shear_capacity_kn: float | None = Field(None, gt=0)
    direction_deg: float = Field(0.0, ge=0.0, le=360.0)
    stilt_shape: Literal["square", "circular"] = "square"
    overturning_capacity_kn_m: float | None = Field(None, gt=0)


def _flux_and_speeds(q, axis):
    h = np.maximum(q[..., 0], 0.0)
    wet = h > H_DRY
    safe_h = np.where(wet, h, 1.0)
    u = np.where(wet, q[..., axis + 1] / safe_h, 0.0)
    flux = q * u[..., None]
    flux[..., axis + 1] += 0.5 * G * h**2
    c = np.sqrt(G * h)
    return flux, u - c, u + c


def _hll_divergence(q, solid, axis, inlet):
    """Harten-Lax-van Leer (HLL) Riemann flux with reflecting solid wall boundaries."""
    state = np.moveaxis(q, axis, 0)
    wall = np.moveaxis(solid, axis, 0)
    left = np.concatenate((state[:1], state))
    right = np.concatenate((state, state[-1:]))
    if axis == 0:
        left[0] = inlet
    else:
        left[0, :, 2] *= -1
        right[-1, :, 2] *= -1

    # Reflecting ghost state across solid faces.
    left[1:][wall] = right[1:][wall]
    left[1:, :, axis + 1][wall] *= -1
    right[:-1][wall] = left[:-1][wall]
    right[:-1, :, axis + 1][wall] *= -1

    fl, sl_l, sr_l = _flux_and_speeds(left, axis)
    fr, sl_r, sr_r = _flux_and_speeds(right, axis)
    sl = np.minimum(sl_l, sl_r)
    sr = np.maximum(sr_l, sr_r)

    denom = np.where((sr - sl) > 1e-12, sr - sl, 1.0)
    hll = (sr[..., None] * fl - sl[..., None] * fr + (sl * sr)[..., None] * (right - left)) / denom[..., None]
    flux = np.where(sl[..., None] >= 0.0, fl, np.where(sr[..., None] <= 0.0, fr, hll))
    return np.moveaxis(np.diff(flux, axis=0), 0, axis)


def _rhs(state, solid, dx, dy, inlet):
    return -(_hll_divergence(state, solid, 0, inlet) / dx + _hll_divergence(state, solid, 1, inlet) / dy)


def shallow_water(mesh, building, surge):
    """2D shallow-water solver using HLL Riemann fluxes and 2nd-order SSP-RK2 (Heun) time integration."""
    t0 = perf_counter()
    depth = max(float(surge.depth_m), 0.0)
    angle_rad = float(np.radians(surge.direction_deg % 360.0))
    aligned_mesh = rotate_mesh_z(mesh, -angle_rad)

    eff_depth, eff_width = max(float(aligned_mesh.extents[0]), 1e-6), max(float(aligned_mesh.extents[1]), 1e-6)
    if abs(angle_rad) < 1e-12:
        dx, dy = max(building.depth / 10, 1e-6), max(building.width / 10, 1e-6)
    else:
        dx, dy = max(eff_depth / 10, 1e-6), max(eff_width / 10, 1e-6)

    x, y = (np.arange(40) - 17.5) * dx, (np.arange(30) - 14.5) * dy
    base = building.stilt_height
    level = base + min(depth - base, building.height) / 2 if depth > base else depth / 2
    solid = solid_grid(aligned_mesh, x, y, np.array([level]))[..., 0] if depth > H_DRY else np.zeros((40, 30), bool)
    speed = surge.froude * np.sqrt(G * depth)
    inlet = np.array([depth, depth * speed, 0.0])
    state = np.broadcast_to(inlet, (*solid.shape, 3)).copy()
    state[solid] = 0.0

    elapsed = 0.0
    steps = 0
    dt_history = []
    max_froude_local = 0.0

    if depth > H_DRY:
        for _ in range(48):
            h = np.maximum(state[..., 0], 0.0)
            wet = h > H_DRY
            wave = np.sqrt(G * h)
            safe_h = np.where(wet, h, 1.0)
            u = np.where(wet, np.abs(state[..., 1]) / safe_h, 0.0)
            v = np.where(wet, np.abs(state[..., 2]) / safe_h, 0.0)
            max_rate = float(np.max(u + wave) / dx + np.max(v + wave) / dy)
            if not np.isfinite(max_rate) or max_rate <= 0.0:
                break
            dt = CFL / max_rate
            dt_history.append(dt)

            # Stage 1 (SSP-RK2)
            q1 = state + dt * _rhs(state, solid, dx, dy, inlet)
            q1[solid | (q1[..., 0] <= H_DRY)] = 0.0
            # Stage 2 (SSP-RK2)
            state = 0.5 * state + 0.5 * (q1 + dt * _rhs(q1, solid, dx, dy, inlet))
            state[solid | (state[..., 0] <= H_DRY)] = 0.0

            elapsed += dt
            steps += 1

        h_final = np.maximum(state[..., 0], 0.0)
        wet_final = h_final > H_DRY
        if np.any(wet_final):
            spd_final = np.hypot(state[..., 1][wet_final], state[..., 2][wet_final]) / h_final[wet_final]
            max_froude_local = float(np.max(spd_final / np.sqrt(G * h_final[wet_final])))

    wet_fraction = float(np.mean(state[..., 0] > H_DRY))
    runtime_ms = (perf_counter() - t0) * 1000.0
    grid = {
        "x_m": x.tolist(),
        "y_m": y.tolist(),
        "elapsed_s": float(elapsed),
        "depth_m": state[..., 0].tolist(),
        "max_depth_m": float(state[..., 0].max()),
    }
    solver = {
        "method": "hll_ssp_rk2",
        "steps": steps,
        "cfl": CFL,
        "min_dt_s": round(float(min(dt_history)), 5) if dt_history else 0.0,
        "max_dt_s": round(float(max(dt_history)), 5) if dt_history else 0.0,
        "max_froude_local": round(max_froude_local, 4),
        "wet_cell_fraction": round(wet_fraction, 4),
        "runtime_ms": round(runtime_ms, 2),
    }
    return grid, solver


def solve_surge(mesh, building, surge):
    grid, solver = shallow_water(mesh, building, surge)
    angle_deg = float(surge.direction_deg % 360.0)
    angle_rad = float(np.radians(angle_deg))
    c, s = float(np.cos(angle_rad)), float(np.sin(angle_rad))
    b_eff = building.width * abs(c) + building.depth * abs(s)

    # Use incident stillwater and approach velocity, avoiding double-counting run-up.
    depth = float(surge.depth_m)
    speed = float(surge.froude * np.sqrt(G * depth))
    cd = SURGE["hydrodynamic_drag_coeff_cdw"]
    cdb = SURGE["breaking_wave_coeff_cdb"]

    col_cd = cd["circular_column"] if surge.stilt_shape == "circular" else cd["square_column"]
    col_cdb = cdb["circular_column"] if surge.stilt_shape == "circular" else cdb["square_column"]

    legs = min(depth, building.stilt_height)
    wall = max(0.0, min(depth - legs, building.height))
    mitigation = factor(building, "surge")

    # Decomposed hydrodynamic drag (kN)
    stilt_drag_kn = 0.5 * RHO * speed**2 * (4.0 * building.column_width * legs * col_cd) * mitigation / 1000.0
    wall_drag_kn = 0.5 * RHO * speed**2 * (b_eff * wall * cd["solid_wall_max"]) * mitigation / 1000.0
    drag = stilt_drag_kn + wall_drag_kn

    # Exact hydrostatic force (kN) and overturning moment (kN*m) over submerged wall [h1, h2]
    h1 = legs
    h2 = legs + wall
    static = RHO * G * b_eff * wall * (depth - h1 - wall / 2.0) / 1000.0 if wall > 0 else 0.0
    hydrostatic_moment_kn_m = (
        GAMMA_W * b_eff * (0.5 * depth * (h2**2 - h1**2) - (h2**3 - h1**3) / 3.0)
        if wall > 0 else 0.0
    )

    # Hydrodynamic overturning moment about grade z = 0 (kN*m)
    z_legs = legs / 2.0
    z_wall = legs + wall / 2.0
    hydrodynamic_moment_kn_m = stilt_drag_kn * z_legs + wall_drag_kn * z_wall
    total_surge_moment_kn_m = hydrodynamic_moment_kn_m + hydrostatic_moment_kn_m

    # Breaking wave slam & waterborne debris impact (ASCE 7 Ch. 5 / FEMA P-55)
    hb = SURGE["breaking_wave_height_ratio_Hb_over_ds"] * depth
    if depth > 0:
        if wall > 0:
            # Wave slam acts across wall width when surge reaches superstructure.
            breaking_wave_kn = 0.5 * GAMMA_W * col_cdb * b_eff * (hb**2) * mitigation
        else:
            # Wave slam acts on the 4 stilt columns only.
            breaking_wave_kn = 0.5 * GAMMA_W * col_cdb * (4.0 * building.column_width) * (hb**2) * mitigation
        breaking_wave_moment_kn_m = breaking_wave_kn * depth
        debris_cfg = SURGE["debris_impact"]
        debris_impact_kn = (np.pi * debris_cfg["standard_mass_kg"] * speed) / (2.0 * debris_cfg["impact_duration_s"]) / 1000.0
        debris_moment_kn_m = debris_impact_kn * depth
        submerged_vol = 4.0 * (building.column_width**2) * legs + building.width * building.depth * wall
        buoyancy_uplift_kn = GAMMA_W * submerged_vol
    else:
        breaking_wave_kn = 0.0
        breaking_wave_moment_kn_m = 0.0
        debris_impact_kn = 0.0
        debris_moment_kn_m = 0.0
        buoyancy_uplift_kn = 0.0

    # Resolve surge overturning moment into global (Mx, My) vector:
    # Surge force along d = (cos, sin) produces moment M = (0, 0, z) x (F cos, F sin, 0) = (-M sin, M cos, 0).
    moment_x = -total_surge_moment_kn_m * s
    moment_y = total_surge_moment_kn_m * c
    base_shear = drag + static
    eff_arm = total_surge_moment_kn_m / base_shear if base_shear > 1e-6 else 0.0

    return {
        "grid": grid,
        "direction_deg": angle_deg,
        "approach_speed_m_s": float(speed),
        "hydrodynamic_base_shear_kn": float(drag),
        "hydrostatic_kn": float(static),
        "base_shear_kn": float(base_shear),
        "overturning": {
            "hydrodynamic_moment_kn_m": round(float(hydrodynamic_moment_kn_m), 3),
            "hydrostatic_moment_kn_m": round(float(hydrostatic_moment_kn_m), 3),
            "total_overturning_moment_kn_m": round(float(total_surge_moment_kn_m), 3),
            "breaking_wave_moment_kn_m": round(float(breaking_wave_moment_kn_m), 3),
            "total_with_wave_kn_m": round(float(total_surge_moment_kn_m + breaking_wave_moment_kn_m), 3),
            "moment_x_kn_m": round(float(moment_x), 3),
            "moment_y_kn_m": round(float(moment_y), 3),
            "effective_lever_arm_m": round(float(eff_arm), 3),
            "stilt_drag_kn": round(float(stilt_drag_kn), 3),
            "wall_drag_kn": round(float(wall_drag_kn), 3),
            "effective_breadth_m": round(float(b_eff), 3),
        },
        "wave_and_debris": {
            "breaking_wave_height_m": round(float(hb), 3),
            "breaking_wave_force_kn": round(float(breaking_wave_kn), 3),
            "debris_impact_force_kn": round(float(debris_impact_kn), 3),
            "debris_impact_moment_kn_m": round(float(debris_moment_kn_m), 3),
            "buoyancy_uplift_kn": round(float(buoyancy_uplift_kn), 3),
        },
        "solver": solver,
    }
