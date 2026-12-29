from typing import Literal

import numpy as np
from pydantic import Field

from .codes import CODES, CP, LIMITS, PHYS, factor, interpolate
from .geometry import Inputs, solid_grid

SHAPE = (48, 32, 32)


class Wind(Inputs):
    speed_m_s: float = Field(44, ge=0, le=150)
    terrain: Literal["open", "coastal", "urban"] = "coastal"


def profile(z, wind):
    terrain = CODES["terrain_profiles"][wind.terrain]
    height = np.clip(z, terrain["z_min_m"], terrain["gradient_height_zg_m"])
    return wind.speed_m_s * (height / PHYS["reference_height_m"]) ** terrain["power_law_exponent_alpha"]


def flow_field(mesh, wind):
    # Staggered fluxes, fixed inlet/outlet flow and zero normal flux on solids.
    length, width, height = np.maximum(mesh.extents, 1e-6)
    delta = np.array([length / 10, width / 10, height / 16])
    axes = [(np.arange(n) + 0.5 - offset) * step
            for n, offset, step in zip(SHAPE, (19, 16, 0), delta)]
    x, y, z = axes
    solid = solid_grid(mesh, *axes)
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
    source[solid] = 0
    diagonal[diagonal == 0] = 1
    # Weighted Jacobi for the pressure-like perturbation potential (u = u_inlet - grad(phi)).
    for _ in range(96):
        rhs = source.copy()
        for a, b, weight in links:
            rhs[a] += weight * phi[b]
            rhs[b] += weight * phi[a]
        phi += 0.85 * (rhs / diagonal - phi)
    velocity = np.zeros((*SHAPE, 3))
    for axis, (a, b, weight) in enumerate(links):
        field = velocity[..., axis]
        flux = (phi[a] - phi[b]) / delta[axis]
        if axis == 0:
            flux += inlet[a]
            field[[0, -1]] = inlet[[0, -1]] / 2
        flux[weight == 0] = 0
        field[a] += flux / 2
        field[b] += flux / 2
    # A decaying velocity deficit trails the last obstacle in each ray.
    trailing = np.max(np.where(solid, x[:, None, None], -np.inf), axis=0)
    has_solid = np.isfinite(trailing)
    distance = np.where(has_solid, x[:, None, None] - trailing, 0.0)
    wake = np.where(has_solid & (distance > 0), np.exp(-np.maximum(distance, 0.0) / width), 0.0)
    velocity[..., 0] *= 1 - 0.55 * wake
    stride = np.s_[::3, ::2, ::2]
    xyz = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    samples = np.concatenate((xyz[stride], velocity[stride]), axis=-1)
    return {"grid_shape": list(SHAPE), "vectors": samples[~solid[stride]].round(5).tolist()}


def surface_pressures(mesh, building, wind, glass, imported=False):
    b = building
    normals = mesh.face_normals
    centers = mesh.triangles_center
    eave = b.height + b.stilt_height
    height = (eave + mesh.bounds[1, 2]) / 2
    rule = CP["edge_zone_width_rule"]
    strip = max(min(rule["width_fraction"] * b.width, rule["height_fraction"] * height),
                rule["min_width_fraction"] * b.width, rule["absolute_min_m"])
    # Probe corners and edges even on a two-triangle roof.
    edges = (mesh.triangles + np.roll(mesh.triangles, 1, axis=1)) / 2
    samples = np.concatenate([mesh.triangles, edges], axis=1)
    points = np.concatenate([centers[:, None], 0.98 * samples + 0.02 * centers[:, None]], axis=1)
    x, y, z = points.reshape(-1, 3).T
    nx, _, nz = np.repeat(normals, points.shape[1], axis=0).T
    roof = nz >= 0.49 if imported else (nz > 0.1) & (z >= eave - 1e-7)
    active = roof | ((nz > -0.49) & (z > b.stilt_height))
    scale = 1 - b.taper_ratio * np.clip((z - b.stilt_height) / b.height, 0, 1)
    dx, dy = b.depth * scale / 2 - abs(x), b.width * scale / 2 - abs(y)
    margin = np.maximum(strip, b.corner_chamfer * scale + 0.01)
    corner = (dx <= margin) & (dy <= margin)
    front = (nx < -0.5) & ~roof
    walls, flat = CP["walls"], CP["flat_roof"]
    leeward = interpolate(walls["leeward_by_L_over_B"], "L_over_B", b.depth / b.width, "local_cladding")
    wall_corner = walls["corner_zone5"]["low_rise_h_le_18m" if height <= 18 else "high_rise_h_gt_18m"]
    run = x + b.depth * scale / 2
    masks = [roof & corner, roof & (run <= height / 2), roof & (run <= height),
             roof, front, corner, nx > 0.5]
    zones = np.select(masks, ["roof_corner", "roof_edge", "roof_interior", "roof_leeward",
                              "windward", "wall_corner", "leeward"], default="side")
    coefficients = [flat[key]["local_cladding"] for key in
                    ("corner_zone3", "windward_edge_zone2", "interior_zone1", "leeward_zone1_prime")]
    cp = np.select(masks, [*coefficients, walls["windward"]["local_cladding"],
                           wall_corner, leeward], default=walls["side"]["local_cladding"])
    cp_suction = cp.copy()
    if b.roof_pitch > 10:
        table = CP["pitched_roof_by_angle_deg"]
        def slope(key):
            return interpolate(table, "angle_deg", b.roof_pitch, key)
        w_min, w_max = slope("windward_min"), slope("windward_max")
        w_ctrl = w_max if abs(w_max) > abs(w_min) else w_min
        cp[roof] = np.where(nx[roof] < 0, w_ctrl, slope("leeward"))
        cp[roof & corner] = slope("corner_local")
        cp_suction[roof] = np.where(nx[roof] < 0, w_min, slope("leeward"))
        cp_suction[roof & corner] = slope("corner_local")
    multiplier = np.where(corner & ~front, factor(b, "corner_suction"),
                          np.where(roof & (cp <= 0), factor(b, "uplift"), factor(b, "drag")))
    code = CODES["wind_codes"]["is875_part3"]
    adjustment = max(code["min_design_pressure_ratio"], code["combination_factor_kc"] *
                     code["directionality_factor_kd"]["cyclonic_region"] *
                     code["area_averaging_factor_ka"]["lt_10_m2"])
    pressure = PHYS["is875_pressure_coeff_si"] * profile(np.where(front, z, height), wind)**2
    design = pressure * adjustment * multiplier / 1000
    internal = CP["internal_pressure"]["is875_cpi"]
    enclosed = internal["enclosed_low_permeability"]
    net = np.where(cp > 0, cp + enclosed, cp - enclosed) * design
    limit = LIMITS["glass_facades"][glass]
    breach = bool(limit["triggers_internal_breach"] and np.any(active & front & (net > limit["ultimate_kpa"])))
    if breach:
        # Retain the initiating windward load in the pre/post-breach envelope.
        suction_mult = np.where(corner & ~front, factor(b, "corner_suction"),
                                np.where(roof, factor(b, "uplift"), factor(b, "drag")))
        after = (cp_suction - internal["breached_dominant_opening"]) * (pressure * adjustment * suction_mult / 1000)
        use_after = abs(after) > abs(net)
        net = np.where(use_after, after, net)
        cp = np.where(use_after, cp_suction, cp)
    results = []
    for name in np.unique(zones[active]):
        ids = np.flatnonzero(active & (zones == name))
        i = ids[abs(net[ids]).argmax()]
        results.append({"zone": str(name), "point_m": [float(x[i]), float(y[i]), float(z[i])],
                        "cp": float(cp[i]), "pressure_kpa": float(net[i])})
    return {"surfaces": results, "breached": breach}


def solve_wind(mesh, building, wind, glass, imported=False):
    return {**flow_field(mesh, wind), **surface_pressures(mesh, building, wind, glass, imported)}
