import numpy as np
from pydantic import Field

from .codes import CODES, PHYS, factor
from .geometry import Inputs, solid_grid

SURGE = CODES["storm_surge"]
G = PHYS["gravity_m_s2"]
RHO = PHYS["seawater_density_kg_m3"]


class Surge(Inputs):
    depth_m: float = Field(0, ge=0, le=30)
    froude: float = Field(SURGE["velocity_froude_coeff_default"], ge=0.5, le=1.5)
    shear_capacity_kn: float | None = Field(None, gt=0)


H_DRY = 1e-4


def _flux(q, axis):
    h = np.maximum(q[..., 0], 0.0)
    wet = h > H_DRY
    velocity = np.where(wet, q[..., axis + 1] / np.where(wet, h, 1.0), 0.0)
    flux = q * velocity[..., None]
    flux[..., axis + 1] += 0.5 * G * h**2
    return flux, np.abs(velocity) + np.sqrt(G * h)


def _divergence(q, solid, axis, inlet):
    # Rusanov flux with reflected normal momentum at each solid face.
    state = np.moveaxis(q, axis, 0)
    wall = np.moveaxis(solid, axis, 0)
    left = np.concatenate((state[:1], state))
    right = np.concatenate((state, state[-1:]))
    if axis == 0:
        left[0] = inlet
    else:
        left[0, :, 2] *= -1
        right[-1, :, 2] *= -1
    left[1:][wall] = right[1:][wall]
    left[1:, :, axis + 1][wall] *= -1
    right[:-1][wall] = left[:-1][wall]
    right[:-1, :, axis + 1][wall] *= -1
    fl, sl = _flux(left, axis)
    fr, sr = _flux(right, axis)
    flux = (fl + fr - np.maximum(sl, sr)[..., None] * (right - left)) / 2
    return np.moveaxis(np.diff(flux, axis=0), 0, axis)


def shallow_water(mesh, building, surge):
    depth = max(float(surge.depth_m), 0.0)
    dx, dy = max(building.depth / 10, 1e-6), max(building.width / 10, 1e-6)
    x, y = (np.arange(40) - 17.5) * dx, (np.arange(30) - 14.5) * dy
    base = building.stilt_height
    level = base + min(depth - base, building.height) / 2 if depth > base else depth / 2
    solid = solid_grid(mesh, x, y, np.array([level]))[..., 0] if depth > H_DRY else np.zeros((40, 30), bool)
    speed = surge.froude * np.sqrt(G * depth)
    inlet = np.array([depth, depth * speed, 0.0])
    state = np.broadcast_to(inlet, (*solid.shape, 3)).copy()
    state[solid] = 0.0
    elapsed = 0.0
    if depth > H_DRY:
        for _ in range(48):
            h = np.maximum(state[..., 0], 0.0)
            wet = h > H_DRY
            wave = np.sqrt(G * h)
            u, v = np.moveaxis(
                np.where(wet[..., None], np.abs(state[..., 1:]) / np.where(wet[..., None], h[..., None], 1.0), 0.0),
                -1, 0,
            )
            max_rate = float(np.max(u + wave) / dx + np.max(v + wave) / dy)
            if not np.isfinite(max_rate) or max_rate <= 0.0:
                break
            dt = 0.42 / max_rate
            state -= dt * (_divergence(state, solid, 0, inlet) / dx +
                           _divergence(state, solid, 1, inlet) / dy)
            state[solid | (state[..., 0] <= H_DRY)] = 0.0
            elapsed += dt
    return {"x_m": x.tolist(), "y_m": y.tolist(), "elapsed_s": float(elapsed),
            "depth_m": state[..., 0].tolist(), "max_depth_m": float(state[..., 0].max())}


def solve_surge(mesh, building, surge):
    grid = shallow_water(mesh, building, surge)
    # Use incident stillwater and approach velocity, avoiding double-counting run-up.
    depth = surge.depth_m
    speed = surge.froude * np.sqrt(G * depth)
    cd = SURGE["hydrodynamic_drag_coeff_cdw"]
    legs = min(depth, building.stilt_height)
    wall = min(depth - legs, building.height)
    area_cd = (4 * building.column_width * legs * cd["square_column"] +
               building.width * wall * cd["solid_wall_max"])
    mitigation = factor(building, "surge")
    drag = 0.5 * RHO * speed**2 * area_cd * mitigation / 1000
    static = RHO * G * building.width * wall * (depth - legs - wall / 2) / 1000
    return {"grid": grid, "approach_speed_m_s": float(speed),
            "hydrodynamic_base_shear_kn": float(drag), "hydrostatic_kn": static,
            "base_shear_kn": float(drag + static)}
