"""360-degree boundary-layer wind flow, surface pressures, force/moment integration, and directional sweep."""

from typing import Literal

import numpy as np
from pydantic import Field
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import cg

from .codes import CODES, CP, PHYS, factor, interpolate
from .geometry import Inputs, rotate_mesh_z, solid_grid
from .materials import MATERIALS_DB

SHAPE = (48, 32, 32)


class Wind(Inputs):
    speed_m_s: float = Field(44, ge=0, le=150)
    terrain: Literal["open", "coastal", "urban"] = "coastal"
    angle_deg: float = Field(0.0, ge=-360.0, le=360.0)
    standard: Literal["is875", "asce7"] = "is875"
    risk_category: Literal["general_50yr", "important_100yr", "temporary_5yr"] = "general_50yr"
    cyclonic_importance: Literal["general_structures", "industrial", "post_cyclone_critical"] = "general_structures"
    topography_factor: float = Field(1.0, ge=1.0, le=1.5)


def _wind_factors(wind: Wind) -> tuple[float, float, float]:
    """Return (k1, k3, k4) for IS 875 or (1.0, kzt, 1.0) for ASCE 7."""
    k3 = float(wind.topography_factor)
    if wind.standard == "asce7":
        return 1.0, k3, 1.0
    is875 = CODES["wind_codes"]["is875_part3"]
    if wind.risk_category == "important_100yr":
        k1 = is875["risk_factor_k1"]["important_100yr_vb50" if wind.speed_m_s >= 47 else "important_100yr_vb44"]
    else:
        k1 = is875["risk_factor_k1"][wind.risk_category]
    k4 = is875["cyclonic_importance_k4"][wind.cyclonic_importance]
    return float(k1), k3, float(k4)


def profile(z, wind: Wind):
    """Boundary-layer 3-second gust speed V(z) in m/s for IS 875 (Part 3):2015 or ASCE 7-22."""
    terrain = CODES["terrain_profiles"][wind.terrain]
    z_arr = np.asarray(z, dtype=float)
    if wind.standard == "asce7":
        asce = CODES["wind_codes"]["asce7_22"]
        h_eff = np.clip(z_arr, terrain["z_min_kz_asce_m"], terrain["gradient_height_zg_m"])
        kz = asce["kz_formula_multiplier"] * (h_eff / terrain["gradient_height_zg_m"]) ** (2.0 / terrain["gust_alpha_hat"])
        ke = asce["ground_elevation_factor_ke_sea_level"]
        return wind.speed_m_s * np.sqrt(kz * wind.topography_factor * ke)
    height = np.clip(z_arr, terrain["z_min_m"], terrain["gradient_height_zg_m"])
    base_k2 = terrain["is875_k2_table"]["10"]
    k1, k3, k4 = _wind_factors(wind)
    return wind.speed_m_s * k1 * k3 * k4 * base_k2 * (height / PHYS["reference_height_m"]) ** terrain["power_law_exponent_alpha"]


def _rotate_xy(x, y, angle_deg: float):
    rad = np.radians(angle_deg)
    c, s = float(np.cos(rad)), float(np.sin(rad))
    return x * c - y * s, x * s + y * c


def flow_field(mesh, wind: Wind):
    """360-degree potential flow solver using Jacobi-Preconditioned Conjugate Gradient (PCG) with wake model."""
    angle = float(wind.angle_deg) % 360.0
    local_mesh = rotate_mesh_z(mesh, -angle)
    length, width, height = np.maximum(local_mesh.extents, 1e-6)
    delta = np.array([length / 10, width / 10, height / 16])
    axes = [(np.arange(n) + 0.5 - offset) * step
            for n, offset, step in zip(SHAPE, (19, 16, 0), delta)]
    x, y, z = axes
    solid = solid_grid(local_mesh, *axes)
    fluid = ~solid
    inlet = np.broadcast_to(profile(z, wind), SHAPE)
    phi, diagonal, source = np.zeros((3, *SHAPE))
    links = []
    for axis, step in enumerate(delta):
        left, right = [slice(None)] * 3, [slice(None)] * 3
        left[axis], right[axis] = slice(None, -1), slice(1, None)
        a, b = tuple(left), tuple(right)
        open_face = ~(solid[a] | solid[b])
        weight = open_face / step**2
        diagonal[a] += weight
        diagonal[b] += weight
        if axis == 0:
            blocked = (~open_face) * inlet[a] / step
            source[a] += blocked
            source[b] -= blocked
        links.append((a, b, weight))
    interior = np.ones(SHAPE, dtype=bool)
    interior[0] = False
    interior[-1] = False
    fluid_interior = fluid & interior
    source[~fluid_interior] = 0.0
    diagonal[diagonal == 0] = 1.0

    # Assemble compact SPD CSR matrix on interior fluid cells and solve with Jacobi-PCG.
    n_unk = int(np.count_nonzero(fluid_interior))
    b_vec = source[fluid_interior]
    init_res = float(np.linalg.norm(b_vec)) if n_unk > 0 else 0.0
    final_res = init_res
    iterations = 0
    if n_unk > 0 and init_res > 1e-12:
        idx_map = np.full(SHAPE, -1, dtype=np.int32)
        idx_map[fluid_interior] = np.arange(n_unk, dtype=np.int32)
        diag_vals = diagonal[fluid_interior]
        rows_list = [np.arange(n_unk, dtype=np.int32)]
        cols_list = [np.arange(n_unk, dtype=np.int32)]
        vals_list = [diag_vals]
        for a, b, weight in links:
            ia = idx_map[a]
            ib = idx_map[b]
            valid = (ia >= 0) & (ib >= 0) & (weight > 0)
            if np.any(valid):
                u = ia[valid]
                v = ib[valid]
                w = -weight[valid]
                rows_list.extend((u, v))
                cols_list.extend((v, u))
                vals_list.extend((w, w))
        a_mat = csr_matrix(
            (np.concatenate(vals_list), (np.concatenate(rows_list), np.concatenate(cols_list))),
            shape=(n_unk, n_unk),
        )
        m_pre = diags(1.0 / diag_vals)
        counter = [0]

        def _cb(_xk):
            counter[0] += 1

        x_sol, _ = cg(a_mat, b_vec, M=m_pre, rtol=1e-4, atol=0.0, maxiter=300, callback=_cb)
        iterations = counter[0]
        if np.isfinite(x_sol).all():
            phi[fluid_interior] = x_sol
            final_res = float(np.linalg.norm(b_vec - a_mat @ x_sol))
    else:
        final_res = 0.0

    rel_res = final_res / init_res if init_res > 1e-12 else 0.0
    velocity = np.zeros((*SHAPE, 3))
    face_fluxes = []
    for axis, (a, b, weight) in enumerate(links):
        field = velocity[..., axis]
        flux = (phi[a] - phi[b]) / delta[axis]
        if axis == 0:
            flux += inlet[a]
            field[[0, -1]] = np.where(solid[[0, -1]], 0.0, inlet[[0, -1]] / 2)
        flux[weight == 0] = 0.0
        face_fluxes.append(flux)
        field[a] += flux / 2
        field[b] += flux / 2

    # Compute discrete divergence before wake deficit overlay for solver diagnostics.
    div = np.zeros(SHAPE)
    for axis, (a, b, _) in enumerate(links):
        div[a] += face_fluxes[axis] / delta[axis]
        div[b] -= face_fluxes[axis] / delta[axis]
    max_div = float(np.max(np.abs(div[fluid_interior]))) if np.any(fluid_interior) else 0.0

    # Decaying velocity deficit trailing the last obstacle along each streamwise ray.
    trailing = np.max(np.where(solid, x[:, None, None], -np.inf), axis=0)
    has_solid = np.isfinite(trailing)
    distance = np.where(has_solid, x[:, None, None] - trailing, 0.0)
    wake = np.where(has_solid & (distance > 0), np.exp(-np.maximum(distance, 0.0) / width), 0.0)
    velocity[..., 0] *= 1 - 0.55 * wake
    velocity = np.nan_to_num(velocity, nan=0.0, posinf=0.0, neginf=0.0)

    stride = np.s_[::3, ::2, ::2]
    xyz = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)[stride]
    vel = velocity[stride]
    mask = ~solid[stride]
    xl, yl, zl = xyz[mask].T
    ul, vl, wl = vel[mask].T
    xw, yw = _rotate_xy(xl, yl, angle)
    uw, vw = _rotate_xy(ul, vl, angle)
    samples = np.column_stack((xw, yw, zl, uw, vw, wl))
    return {
        "grid_shape": list(SHAPE),
        "vectors": samples.round(5).tolist(),
        "solver_diagnostics": {
            "method": "jacobi_pcg",
            "iterations": iterations,
            "initial_residual": round(init_res, 6),
            "final_residual": round(final_res, 6),
            "relative_residual": round(rel_res, 6),
            "max_divergence_1_s": round(max_div, 6),
            "converged": bool(rel_res < 1e-3 and max_div < 1e-2),
        },
    }


def integrate_faces(mesh, pressure_kpa):
    """Signed pressure positive inward. Return kN and kN m about the origin at grade."""
    loads = -(pressure_kpa * mesh.area_faces)[:, None] * mesh.face_normals
    return loads.sum(axis=0), np.cross(mesh.triangles_center, loads).sum(axis=0)


def surface_pressures(mesh, building, wind: Wind, glass: str, imported: bool = False):
    """Evaluate 360-degree surface pressures (kPa), breach state, 3D wind forces (kN), and overturning moments (kN*m)."""
    b = building
    angle = float(wind.angle_deg) % 360.0
    local_mesh = rotate_mesh_z(mesh, -angle)

    world_centers = mesh.triangles_center
    local_normals = local_mesh.face_normals
    local_centers = local_mesh.triangles_center

    eave = b.height + b.stilt_height
    height = (eave + float(mesh.bounds[1, 2])) / 2.0
    eff_depth, eff_width = float(local_mesh.extents[0]), float(local_mesh.extents[1])
    eff_depth = max(eff_depth, 1e-6)
    eff_width = max(eff_width, 1e-6)

    rule = CP["edge_zone_width_rule"]
    strip = max(min(rule["width_fraction"] * eff_width, rule["height_fraction"] * height),
                rule["min_width_fraction"] * eff_width, rule["absolute_min_m"])

    # 7 samples per triangle: [centroid, v0, v1, v2, e01, e12, e20]
    w_edges = (mesh.triangles + np.roll(mesh.triangles, 1, axis=1)) / 2.0
    w_samples = np.concatenate([mesh.triangles, w_edges], axis=1)
    w_points = np.concatenate([world_centers[:, None], 0.98 * w_samples + 0.02 * world_centers[:, None]], axis=1)
    xw, yw, z = w_points.reshape(-1, 3).T

    l_edges = (local_mesh.triangles + np.roll(local_mesh.triangles, 1, axis=1)) / 2.0
    l_samples = np.concatenate([local_mesh.triangles, l_edges], axis=1)
    l_points = np.concatenate([local_centers[:, None], 0.98 * l_samples + 0.02 * local_centers[:, None]], axis=1)
    xl, _, _ = l_points.reshape(-1, 3).T

    n_per_tri = w_points.shape[1]
    nx_l, _, nz = np.repeat(local_normals, n_per_tri, axis=0).T
    roof = nz >= 0.49 if imported else (nz > 0.1) & (z >= eave - 1e-7)
    active = roof | ((nz > -0.49) & (z > b.stilt_height))

    # Corner zones are evaluated in the building's physical plan frame (xw, yw) so corners remain accurate at all 360 deg.
    scale = 1.0 - b.taper_ratio * np.clip((z - b.stilt_height) / b.height, 0.0, 1.0)
    dx, dy = b.depth * scale / 2.0 - np.abs(xw), b.width * scale / 2.0 - np.abs(yw)
    margin = np.maximum(strip, b.corner_chamfer * scale + 0.01)
    corner = (dx <= margin) & (dy <= margin)
    front = (nx_l < -0.5) & ~roof
    lee_wall = (nx_l > 0.5) & ~roof

    walls, flat = CP["walls"], CP["flat_roof"]
    leeward = interpolate(walls["leeward_by_L_over_B"], "L_over_B", eff_depth / eff_width, "local_cladding")
    wall_corner = walls["corner_zone5"]["low_rise_h_le_18m" if height <= 18.0 else "high_rise_h_gt_18m"]

    xl_min = float(local_mesh.bounds[0, 0])
    run = xl - xl_min
    masks = [roof & corner, roof & (run <= height / 2.0), roof & (run <= height),
             roof, front, corner, lee_wall]
    zones = np.select(masks, ["roof_corner", "roof_edge", "roof_interior", "roof_leeward",
                              "windward", "wall_corner", "leeward"], default="side")
    coefficients = [flat[key]["local_cladding"] for key in
                    ("corner_zone3", "windward_edge_zone2", "interior_zone1", "leeward_zone1_prime")]
    cp_base = np.select(masks, [*coefficients, walls["windward"]["local_cladding"],
                                wall_corner, leeward], default=walls["side"]["local_cladding"])
    cp_pos, cp_neg = cp_base.copy(), cp_base.copy()

    effective_pitch = 0.0 if getattr(b, "roof_type", "gable") in ("flat", "flat_parapet") else b.roof_pitch
    pitched = effective_pitch > 10.0 and not imported
    if pitched:
        table = CP["pitched_roof_by_angle_deg"]
        def slope(key):
            return interpolate(table, "angle_deg", effective_pitch, key)
        w_min, w_max = slope("windward_min"), slope("windward_max")
        lee_r, cor_r = slope("leeward"), slope("corner_local")
        cp_pos[roof] = np.where(nx_l[roof] < 0, w_max, lee_r)
        cp_neg[roof] = np.where(nx_l[roof] < 0, w_min, lee_r)
        cp_pos[roof & corner] = cor_r
        cp_neg[roof & corner] = cor_r

    # Avoid double-counting gable/hip pitch reduction when pitched_roof_by_angle_deg is already applied.
    b_no_pitch = b.model_copy(update={"roof_pitch": 0.0, "roof_type": "flat"}) if pitched else b
    hip_corner_bonus = (0.58 / 0.65) if (pitched and getattr(b, "roof_type", "gable") == "hip") else 1.0
    m_corner = np.where(roof, factor(b_no_pitch, "corner_suction", include_roof_geometry=not pitched) * hip_corner_bonus,
                        factor(b, "corner_suction", include_roof_geometry=False))
    m_uplift = np.where(roof, factor(b_no_pitch, "uplift", include_roof_geometry=not pitched) * (0.55 / 0.68 if (pitched and getattr(b, "roof_type", "gable") == "hip") else 1.0),
                        factor(b, "uplift", include_roof_geometry=False))
    m_drag = np.where(roof, factor(b_no_pitch, "drag", include_roof_geometry=not pitched),
                      factor(b, "drag", include_roof_geometry=False))

    def ext_mult(cp_arr):
        return np.where(corner & ~front, m_corner, np.where(roof & (cp_arr <= 0), m_uplift, m_drag))

    v_eval = profile(np.where(front, z, height), wind)
    if wind.standard == "asce7":
        asce = CODES["wind_codes"]["asce7_22"]
        # profile() already incorporates sqrt(Kz * Kzt * Ke), so 0.613 * V_eval^2 = q_z (Pa).
        pressure_pa = PHYS["asce_pressure_coeff_si"] * v_eval ** 2
        adjustment = asce["directionality_factor_kd"]["buildings_cc"] * asce["gust_effect_factor_rigid_G"]
        internal = CP["internal_pressure"]["asce7_gcpi"]
        enclosed = internal["enclosed"]
        breached_cpi = internal["partially_enclosed_breached"]
        global_adjustment = asce["directionality_factor_kd"]["buildings_mwfrs"] * asce["gust_effect_factor_rigid_G"]
    else:
        code = CODES["wind_codes"]["is875_part3"]
        pressure_pa = PHYS["is875_pressure_coeff_si"] * v_eval ** 2
        adjustment = max(code["min_design_pressure_ratio"], code["combination_factor_kc"] *
                         code["directionality_factor_kd"]["cyclonic_region"] *
                         code["area_averaging_factor_ka"]["lt_10_m2"])
        internal = CP["internal_pressure"]["is875_cpi"]
        enclosed = internal["enclosed_low_permeability"]
        breached_cpi = internal["breached_dominant_opening"]
        global_adjustment = max(code["min_design_pressure_ratio"], code["combination_factor_kc"] *
                                code["directionality_factor_kd"]["cyclonic_region"] *
                                code["area_averaging_factor_ka"]["gt_100_m2"])

    base_design_kpa = pressure_pa * adjustment / 1000.0
    net_inward = (cp_pos * ext_mult(cp_pos) + enclosed) * base_design_kpa
    net_suction = (cp_neg * ext_mult(cp_neg) - enclosed) * base_design_kpa
    pick_inward = np.abs(net_inward) > np.abs(net_suction)
    net = np.where(pick_inward, net_inward, net_suction)
    cp = np.where(pick_inward, cp_pos, cp_neg)

    limit = MATERIALS_DB.get("glass_facades", glass)
    breach = bool(limit.get("triggers_internal_breach", True) and np.any(active & front & (net > limit["ultimate_kpa"])))
    if breach:
        after = (cp_neg * ext_mult(cp_neg) - breached_cpi) * base_design_kpa
        use_after = np.abs(after) > np.abs(net)
        net = np.where(use_after, after, net)
        cp = np.where(use_after, cp_neg, cp)

    results = []
    for name in np.unique(zones[active]):
        ids = np.flatnonzero(active & (zones == name))
        i = ids[np.abs(net[ids]).argmax()]
        results.append({
            "zone": str(name),
            "point_m": [round(float(xw[i]), 4), round(float(yw[i]), 4), round(float(z[i]), 4)],
            "cp": round(float(cp[i]), 4),
            "pressure_kpa": round(float(net[i]), 4),
        })

    # Integrate 3D wind forces (kN) and overturning moments (kN*m) over active triangle centroids.
    # One coherent external loading case, independent of the local cladding
    # envelope and breach check. Use the first sample (face centroid) only.
    centers = slice(None, None, n_per_tri)
    on_roof = roof[centers]
    lee_cp = interpolate(walls["leeward_by_L_over_B"], "L_over_B", eff_depth / eff_width, "mwfrs")
    wall_cp = np.select([front[centers], lee_wall[centers]],
                        [walls["windward"]["mwfrs"], lee_cp], default=walls["side"]["mwfrs"])
    if pitched:
        roof_cp = np.where(nx_l[centers] < -1e-8, w_min, lee_r)
    else:
        roof_cp = np.select([run[centers] <= height / 2, run[centers] <= height],
                            [flat["windward_edge_zone2"]["mwfrs"], flat["interior_zone1"]["mwfrs"]],
                            default=flat["leeward_zone1_prime"]["mwfrs"])
    exterior_cp = np.where(on_roof, roof_cp, wall_cp)
    modifier = np.where(on_roof & (exterior_cp <= 0), m_uplift[centers], m_drag[centers])
    global_pressure = exterior_cp * modifier * pressure_pa[centers] * global_adjustment / 1000.0
    total_force, total_moment = integrate_faces(mesh, np.where(active[centers], global_pressure, 0.0))

    rad = np.radians(angle)
    dir_vec = np.array([np.cos(rad), np.sin(rad), 0.0])
    cross_vec = np.array([-np.sin(rad), np.cos(rad), 0.0])
    drag_kn = float(np.dot(total_force, dir_vec))
    crosswind_kn = float(np.dot(total_force, cross_vec))
    uplift_kn = float(max(0.0, total_force[2]))
    base_shear_kn = float(np.hypot(total_force[0], total_force[1]))
    overturning_kn_m = float(np.hypot(total_moment[0], total_moment[1]))
    torsional_kn_m = float(total_moment[2])
    lever_arm_m = overturning_kn_m / base_shear_kn if base_shear_kn > 1e-9 else 0.0

    active_net = net[active] if np.any(active) else np.array([0.0])
    peak_suction_kpa = float(max(0.0, -np.min(active_net)))
    peak_pressure_kpa = float(max(0.0, np.max(active_net)))

    return {
        "angle_deg": round(angle, 2),
        "standard": wind.standard,
        "surfaces": results,
        "global_load_model": "external_mwfrs_centroid_v1",
        "breached": breach,
        "peak_suction_kpa": round(peak_suction_kpa, 4),
        "peak_pressure_kpa": round(peak_pressure_kpa, 4),
        "drag_force_kn": round(drag_kn, 3),
        "crosswind_force_kn": round(crosswind_kn, 3),
        "uplift_force_kn": round(uplift_kn, 3),
        "base_shear_kn": round(base_shear_kn, 3),
        "overturning_moment_kn_m": round(overturning_kn_m, 3),
        "torsional_moment_kn_m": round(torsional_kn_m, 3),
        "moment_lever_arm_m": round(lever_arm_m, 3),
        "force_vector_kn": [round(float(v), 3) for v in total_force],
        "moment_vector_kn_m": [round(float(v), 3) for v in total_moment],
    }


def sweep_wind_360(mesh, building, wind: Wind, glass: str, step_deg: float = 45.0, imported: bool = False):
    """Run a 360-degree directional wind pressure, shear, and overturning moment sweep."""
    step = max(5.0, min(90.0, float(step_deg)))
    angles = np.arange(0.0, 360.0, step)
    directions = []
    for ang in angles:
        w_ang = wind.model_copy(update={"angle_deg": float(ang)})
        res = surface_pressures(mesh, building, w_ang, glass, imported=imported)
        roof_suction = max(
            [0.0] + [-s["pressure_kpa"] for s in res["surfaces"] if s["zone"].startswith("roof")]
        )
        directions.append({
            "angle_deg": float(ang),
            "peak_suction_kpa": res["peak_suction_kpa"],
            "roof_suction_kpa": round(float(roof_suction), 4),
            "peak_pressure_kpa": res["peak_pressure_kpa"],
            "drag_force_kn": res["drag_force_kn"],
            "uplift_force_kn": res["uplift_force_kn"],
            "base_shear_kn": res["base_shear_kn"],
            "overturning_moment_kn_m": res["overturning_moment_kn_m"],
            "breached": res["breached"],
        })
    worst_suction = max(directions, key=lambda d: d["peak_suction_kpa"])
    worst_moment = max(directions, key=lambda d: d["overturning_moment_kn_m"])
    worst_shear = max(directions, key=lambda d: d["base_shear_kn"])
    return {
        "step_deg": step,
        "count": len(directions),
        "critical_angle_suction_deg": worst_suction["angle_deg"],
        "critical_angle_shear_deg": worst_shear["angle_deg"],
        "critical_angle_moment_deg": worst_moment["angle_deg"],
        "max_suction_kpa": worst_suction["peak_suction_kpa"],
        "max_base_shear_kn": worst_shear["base_shear_kn"],
        "max_overturning_moment_kn_m": worst_moment["overturning_moment_kn_m"],
        "any_breach": any(d["breached"] for d in directions),
        "directions": directions,
    }


def solve_wind(mesh, building, wind: Wind, glass: str, imported: bool = False):
    return {**flow_field(mesh, wind), **surface_pressures(mesh, building, wind, glass, imported)}
