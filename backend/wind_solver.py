from time import perf_counter
from typing import Literal

import numpy as np
from pydantic import Field

from .codes import CODES, CP, PHYS, factor, interpolate
from .geometry import Inputs, rotate_mesh_z, solid_grid
from .materials_db import get_material

SHAPE = (48, 32, 32)


class Wind(Inputs):
    speed_m_s: float = Field(44, ge=0, le=150)
    terrain: Literal["open", "coastal", "urban"] = "coastal"
    direction_deg: float = Field(0.0, ge=0.0, le=360.0)
    solver_tolerance: float = Field(1e-4, gt=0.0, le=0.1)
    max_iterations: int = Field(500, ge=20, le=2000)


def profile(z, wind):
    terrain = CODES["terrain_profiles"][wind.terrain]
    height = np.clip(z, terrain["z_min_m"], terrain["gradient_height_zg_m"])
    return wind.speed_m_s * (height / PHYS["reference_height_m"]) ** terrain["power_law_exponent_alpha"]


def flow_field(mesh, wind):
    """3D potential flow + wake deficit solver using matrix-free Jacobi-preconditioned Conjugate Gradient (PCG)
    in a 360-degree wind-aligned coordinate frame."""
    t0 = perf_counter()
    angle_deg = float(wind.direction_deg % 360.0)
    angle_rad = float(np.radians(angle_deg))
    c, s = float(np.cos(angle_rad)), float(np.sin(angle_rad))

    # Rotate mesh by -angle into wind-aligned frame where wind flows along +x'.
    aligned_mesh = rotate_mesh_z(mesh, -angle_rad)

    length, width, height = np.maximum(aligned_mesh.extents, 1e-6)
    delta = np.array([length / 10, width / 10, height / 16])
    axes = [(np.arange(n) + 0.5 - offset) * step
            for n, offset, step in zip(SHAPE, (19, 16, 0), delta)]
    x, y, z = axes
    solid = solid_grid(aligned_mesh, *axes)
    inlet = np.broadcast_to(profile(z, wind), SHAPE)

    diagonal = np.zeros(SHAPE, dtype=float)
    source = np.zeros(SHAPE, dtype=float)
    links = []
    for axis, step in enumerate(delta):
        left, right = [slice(None)] * 3, [slice(None)] * 3
        left[axis], right[axis] = slice(None, -1), slice(1, None)
        a, b = tuple(left), tuple(right)
        open_face = ~(solid[a] | solid[b])
        weight = open_face / (step * step)
        diagonal[a] += weight
        diagonal[b] += weight
        if axis == 0:
            blocked = (~open_face) * inlet[a] / step
            source[a] += blocked
            source[b] -= blocked
        links.append((a, b, weight))

    source[solid] = 0.0
    fluid = ~solid & (diagonal > 0)
    if np.any(fluid):
        source[fluid] -= float(np.mean(source[fluid]))
    diagonal[diagonal == 0] = 1.0
    inv_diag = 1.0 / diagonal

    phi = np.zeros(SHAPE, dtype=float)
    r = source.copy()
    initial_residual = float(np.linalg.norm(r))
    final_residual = initial_residual
    iterations = 0
    converged = initial_residual == 0.0

    if initial_residual > 0.0:
        z_vec = inv_diag * r
        p = z_vec.copy()
        rz = float(np.sum(r * z_vec))
        tol_abs = wind.solver_tolerance * initial_residual
        for it in range(1, wind.max_iterations + 1):
            iterations = it
            ap = diagonal * p
            for a, b, weight in links:
                ap[a] -= weight * p[b]
                ap[b] -= weight * p[a]
            pap = float(np.sum(p * ap))
            if pap <= 1e-30:
                break
            alpha = rz / pap
            phi += alpha * p
            r -= alpha * ap
            final_residual = float(np.linalg.norm(r))
            if final_residual <= tol_abs:
                converged = True
                break
            z_vec = inv_diag * r
            rz_new = float(np.sum(r * z_vec))
            p = z_vec + (rz_new / rz) * p
            rz = rz_new
    rel_res = final_residual / initial_residual if initial_residual > 0.0 else 0.0

    velocity = np.zeros((*SHAPE, 3), dtype=float)
    divergence = np.zeros(SHAPE, dtype=float)
    for axis, (a, b, weight) in enumerate(links):
        field = velocity[..., axis]
        flux = (phi[a] - phi[b]) / delta[axis]
        if axis == 0:
            flux = flux + inlet[a]
            field[[0, -1]] = inlet[[0, -1]] / 2
        flux = np.where(weight == 0, 0.0, flux)
        field[a] += flux / 2
        field[b] += flux / 2
        divergence[a] += flux / delta[axis]
        divergence[b] -= flux / delta[axis]

    divergence[0] -= inlet[0] / delta[0]
    divergence[-1] += inlet[-1] / delta[0]
    open_cells = ~solid
    max_div = float(np.max(np.abs(divergence[open_cells]))) if np.any(open_cells) else 0.0

    # Global mass flux balance between inlet and outlet planes.
    cell_area = float(delta[1] * delta[2])
    inlet_flux = float(np.sum(velocity[0, :, :, 0][~solid[0]]) * cell_area)
    outlet_flux = float(np.sum(velocity[-1, :, :, 0][~solid[-1]]) * cell_area)
    mass_balance_err = abs(outlet_flux - inlet_flux) / max(abs(inlet_flux), 1e-9)

    # Decaying wake velocity deficit behind the last solid obstacle along each wind ray.
    trailing = np.max(np.where(solid, x[:, None, None], -np.inf), axis=0)
    has_solid = np.isfinite(trailing)
    distance = np.where(has_solid, x[:, None, None] - trailing, 0.0)
    wake = np.where(has_solid & (distance > 0), np.exp(-np.maximum(distance, 0.0) / width), 0.0)
    velocity[..., 0] *= 1 - 0.55 * wake

    stride = np.s_[::3, ::2, ::2]
    xyz = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    fluid_mask = ~solid[stride]
    pts = xyz[stride][fluid_mask]
    vel = velocity[stride][fluid_mask]

    # Rotate coordinates and velocity vectors back into world frame by +angle.
    if abs(angle_rad) >= 1e-12:
        px, py = pts[:, 0].copy(), pts[:, 1].copy()
        pts[:, 0] = px * c - py * s
        pts[:, 1] = px * s + py * c
        vx, vy = vel[:, 0].copy(), vel[:, 1].copy()
        vel[:, 0] = vx * c - vy * s
        vel[:, 1] = vx * s + vy * c

    samples = np.concatenate((pts, vel), axis=-1)
    runtime_ms = (perf_counter() - t0) * 1000.0
    return {
        "grid_shape": list(SHAPE),
        "vectors": samples.round(5).tolist(),
        "direction_deg": angle_deg,
        "direction_vector": [round(c, 6), round(s, 6), 0.0],
        "solver": {
            "method": "jacobi_pcg",
            "iterations": iterations,
            "initial_residual": round(initial_residual, 6),
            "final_residual": round(final_residual, 6),
            "relative_residual": float(f"{rel_res:.3e}"),
            "converged": bool(converged),
            "max_divergence": float(f"{max_div:.3e}"),
            "mass_flux_balance_error": float(f"{mass_balance_err:.3e}"),
            "runtime_ms": round(runtime_ms, 2),
        },
    }


def _evaluate_points(x, y, z, nx, ny, nz, building, wind, glass_limit, imported, height, eave, angle_rad):
    """Evaluate external Cp, zone labels, net pressures (kPa), and breach status at arbitrary surface samples."""
    b = building
    c, s = float(np.cos(angle_rad)), float(np.sin(angle_rad))
    abs_c, abs_s = abs(c), abs(s)

    # Effective plan dimensions projected onto the wind direction.
    b_eff = b.width * abs_c + b.depth * abs_s
    l_eff = b.depth * abs_c + b.width * abs_s

    rule = CP["edge_zone_width_rule"]
    strip = max(
        min(rule["width_fraction"] * b_eff, rule["height_fraction"] * height),
        rule["min_width_fraction"] * b_eff,
        rule["absolute_min_m"],
    )

    roof = nz >= 0.49 if imported else (nz > 0.1) & (z >= eave - 1e-7)
    active = roof | ((nz > -0.49) & (z > b.stilt_height))
    scale = 1 - b.taper_ratio * np.clip((z - b.stilt_height) / b.height, 0, 1)

    # Corner detection in building-local plan coordinates.
    dx, dy = b.depth * scale / 2 - np.abs(x), b.width * scale / 2 - np.abs(y)
    margin = np.maximum(strip, b.corner_chamfer * scale + 0.01)
    corner = (dx <= margin) & (dy <= margin)

    # Wind-aligned normal projection and along-wind run from windward edge.
    n_par = nx * c + ny * s
    x_wind = x * c + y * s
    front = (n_par < -0.5) & ~roof
    back = (n_par > 0.5) & ~roof

    walls, flat = CP["walls"], CP["flat_roof"]
    leeward = interpolate(walls["leeward_by_L_over_B"], "L_over_B", l_eff / max(b_eff, 1e-6), "local_cladding")
    wall_corner = walls["corner_zone5"]["low_rise_h_le_18m" if height <= 18 else "high_rise_h_gt_18m"]

    run = x_wind + l_eff * scale / 2
    masks = [
        roof & corner,
        roof & (run <= height / 2),
        roof & (run <= height),
        roof,
        front,
        corner,
        back,
    ]
    zones = np.select(
        masks,
        ["roof_corner", "roof_edge", "roof_interior", "roof_leeward", "windward", "wall_corner", "leeward"],
        default="side",
    )
    coefficients = [
        flat[key]["local_cladding"]
        for key in ("corner_zone3", "windward_edge_zone2", "interior_zone1", "leeward_zone1_prime")
    ]
    cp = np.select(
        masks,
        [*coefficients, walls["windward"]["local_cladding"], wall_corner, leeward],
        default=walls["side"]["local_cladding"],
    )
    cp_suction = cp.copy()

    # Apply pitched-roof coefficients when wind has significant component normal to the ridge.
    if b.roof_pitch > 10 and abs_c >= 0.35:
        table = CP["pitched_roof_by_angle_deg"]

        def slope(key):
            return interpolate(table, "angle_deg", b.roof_pitch, key)

        w_min, w_max = slope("windward_min"), slope("windward_max")
        w_ctrl = w_max if abs(w_max) > abs(w_min) else w_min
        cp[roof] = np.where(n_par[roof] < 0, w_ctrl, slope("leeward"))
        cp[roof & corner] = slope("corner_local")
        cp_suction[roof] = np.where(n_par[roof] < 0, w_min, slope("leeward"))
        cp_suction[roof & corner] = slope("corner_local")

    multiplier = np.where(
        corner & ~front,
        factor(b, "corner_suction"),
        np.where(roof & (cp <= 0), factor(b, "uplift"), factor(b, "drag")),
    )
    code = CODES["wind_codes"]["is875_part3"]
    adjustment = max(
        code["min_design_pressure_ratio"],
        code["combination_factor_kc"]
        * code["directionality_factor_kd"]["cyclonic_region"]
        * code["area_averaging_factor_ka"]["lt_10_m2"],
    )
    pressure = PHYS["is875_pressure_coeff_si"] * profile(np.where(front, z, height), wind) ** 2
    design = pressure * adjustment * multiplier / 1000.0
    internal = CP["internal_pressure"]["is875_cpi"]
    enclosed = internal["enclosed_low_permeability"]
    net = np.where(cp > 0, cp + enclosed, cp - enclosed) * design

    breach = bool(glass_limit.get("triggers_internal_breach", True) and np.any(active & front & (net > glass_limit["ultimate_kpa"])))
    if breach:
        suction_mult = np.where(
            corner & ~front,
            factor(b, "corner_suction"),
            np.where(roof, factor(b, "uplift"), factor(b, "drag")),
        )
        after = (cp_suction - internal["breached_dominant_opening"]) * (pressure * adjustment * suction_mult / 1000.0)
        use_after = np.abs(after) > np.abs(net)
        net = np.where(use_after, after, net)
        cp = np.where(use_after, cp_suction, cp)

    return zones, cp, net, active, breach, b_eff, l_eff


def _wind_overturning(mesh, building, wind, glass_limit, imported, height, eave, angle_rad, breach_override=None):
    """Integrate aerodynamic surface pressures over mesh triangles to compute base shear and overturning moments."""
    centers = mesh.triangles_center
    normals = mesh.face_normals
    areas = mesh.area_faces
    cx, cy, cz = centers.T
    nx, ny, nz = normals.T

    _, _, net, active, _, b_eff, l_eff = _evaluate_points(
        cx, cy, cz, nx, ny, nz, building, wind, glass_limit, imported, height, eave, angle_rad
    )

    if breach_override:
        c, s = float(np.cos(angle_rad)), float(np.sin(angle_rad))
        n_par = nx * c + ny * s
        roof = nz >= 0.49 if imported else (nz > 0.1) & (cz >= eave - 1e-7)
        front = (n_par < -0.5) & ~roof
        forced_limit = {**glass_limit, "ultimate_kpa": -1.0}
        if np.any(active & front):
            _, _, net, active, _, b_eff, l_eff = _evaluate_points(
                cx, cy, cz, nx, ny, nz, building, wind, forced_limit, imported, height, eave, angle_rad
            )

    face_forces = np.where(active[:, None], -net[:, None] * areas[:, None] * normals, 0.0)
    total_force = face_forces.sum(axis=0)
    fx, fy, fz = float(total_force[0]), float(total_force[1]), float(total_force[2])

    face_moments = np.cross(centers, face_forces)
    total_moment = face_moments.sum(axis=0)
    mx, my, mz = float(total_moment[0]), float(total_moment[1]), float(total_moment[2])

    c, s = float(np.cos(angle_rad)), float(np.sin(angle_rad))
    along_shear = fx * c + fy * s
    cross_shear = -fx * s + fy * c
    resultant_shear = float(np.hypot(fx, fy))

    along_moment = -mx * s + my * c
    cross_moment = -(mx * c + my * s)
    total_overturning = float(np.hypot(mx, my))
    cp_height = abs(along_moment) / abs(along_shear) if abs(along_shear) > 1e-6 else 0.0

    return {
        "base_shear_x_kn": round(fx, 3),
        "base_shear_y_kn": round(fy, 3),
        "along_wind_shear_kn": round(along_shear, 3),
        "cross_wind_shear_kn": round(cross_shear, 3),
        "uplift_force_kn": round(fz, 3),
        "resultant_shear_kn": round(resultant_shear, 3),
        "moment_x_kn_m": round(mx, 3),
        "moment_y_kn_m": round(my, 3),
        "along_wind_moment_kn_m": round(along_moment, 3),
        "cross_wind_moment_kn_m": round(cross_moment, 3),
        "torsion_z_kn_m": round(mz, 3),
        "total_overturning_moment_kn_m": round(total_overturning, 3),
        "center_of_pressure_height_m": round(cp_height, 3),
        "effective_breadth_m": round(float(b_eff), 3),
        "effective_depth_m": round(float(l_eff), 3),
    }


def surface_pressures(mesh, building, wind, glass, imported=False):
    b = building
    normals = mesh.face_normals
    centers = mesh.triangles_center
    eave = b.height + b.stilt_height
    height = (eave + mesh.bounds[1, 2]) / 2
    angle_rad = float(np.radians(wind.direction_deg % 360.0))
    glass_limit = get_material("glass_facades", glass)

    edges = (mesh.triangles + np.roll(mesh.triangles, 1, axis=1)) / 2
    samples = np.concatenate([mesh.triangles, edges], axis=1)
    points = np.concatenate([centers[:, None], 0.98 * samples + 0.02 * centers[:, None]], axis=1)
    x, y, z = points.reshape(-1, 3).T
    nx, ny, nz = np.repeat(normals, points.shape[1], axis=0).T

    zones, cp, net, active, breach, _, _ = _evaluate_points(
        x, y, z, nx, ny, nz, b, wind, glass_limit, imported, height, eave, angle_rad
    )

    results = []
    for name in np.unique(zones[active]):
        ids = np.flatnonzero(active & (zones == name))
        i = ids[np.abs(net[ids]).argmax()]
        results.append({
            "zone": str(name),
            "point_m": [float(x[i]), float(y[i]), float(z[i])],
            "cp": float(cp[i]),
            "pressure_kpa": float(net[i]),
        })

    overturning = _wind_overturning(
        mesh, b, wind, glass_limit, imported, height, eave, angle_rad, breach_override=breach
    )
    return {"surfaces": results, "breached": breach, "overturning": overturning}


def solve_wind(mesh, building, wind, glass, imported=False):
    return {**flow_field(mesh, wind), **surface_pressures(mesh, building, wind, glass, imported)}
