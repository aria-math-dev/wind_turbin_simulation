import math
from pydantic import model_validator

from .geometry import Inputs
from .materials_db import (
    estimate_building_dead_weight_kn,
    estimate_envelope_cost_index,
    get_material,
    has_material,
)


class Materials(Inputs):
    glass: str = "annealed_6mm"
    roof: str = "corrugated_metal_standard_screws"
    structure: str = "rcc_m25_frame"

    @model_validator(mode="after")
    def validate_materials(self):
        if not has_material("glass_facades", self.glass):
            raise ValueError(f"Unknown glass material '{self.glass}'")
        if not has_material("roof_panels", self.roof):
            raise ValueError(f"Unknown roof material '{self.roof}'")
        if not has_material("structural_systems", self.structure):
            raise ValueError(f"Unknown structural material '{self.structure}'")
        return self


def evaluate(wind, surge, materials, capacity, building=None, overturning_capacity_kn_m=None):
    critical = []
    worst = 0.0
    roof_mat = get_material("roof_panels", materials.roof)
    glass_mat = get_material("glass_facades", materials.glass)
    struct_mat = get_material("structural_systems", materials.structure)

    for surface in wind["surfaces"]:
        roof = surface["zone"].startswith("roof")
        limits = roof_mat if roof else glass_mat
        load = abs(surface["pressure_kpa"])
        ratio = load / limits["ultimate_kpa"]
        worst = max(worst, ratio)
        if load > limits["onset_kpa"]:
            critical.append({
                **surface,
                "severity": "ultimate" if ratio > 1 else "onset",
                "utilization": ratio,
                "ultimate_kpa": limits["ultimate_kpa"],
            })

    shear = surge["base_shear_kn"]
    assessed = capacity is not None or shear == 0
    if capacity is not None:
        ratio = shear / capacity
        worst = max(worst, ratio)
        if ratio > 1:
            critical.append({
                "zone": "base",
                "severity": "ultimate",
                "utilization": ratio,
                "base_shear_kn": shear,
                "capacity_kn": capacity,
            })

    # Combined wind + storm-surge overturning moment (vector sum in global X/Y axes).
    w_ot = wind.get("overturning", {})
    s_ot = surge.get("overturning", {})
    comb_mx = float(w_ot.get("moment_x_kn_m", 0.0)) + float(s_ot.get("moment_x_kn_m", 0.0))
    comb_my = float(w_ot.get("moment_y_kn_m", 0.0)) + float(s_ot.get("moment_y_kn_m", 0.0))
    comb_moment = math.hypot(comb_mx, comb_my)

    dead_weight_kn = None
    restoring_moment_kn_m = None
    fos_overturning = None
    cost_index_usd = None
    if building is not None:
        dead_weight_kn = round(estimate_building_dead_weight_kn(building, materials.roof, materials.structure), 2)
        min_plan = min(float(building.width), float(building.depth))
        restoring_moment_kn_m = round(dead_weight_kn * (min_plan / 2.0), 2)
        fos_overturning = round(restoring_moment_kn_m / comb_moment, 3) if comb_moment > 1e-6 else None
        cost_index_usd = estimate_envelope_cost_index(building, materials.glass, materials.roof, materials.structure)

    overturning_assessed = overturning_capacity_kn_m is not None
    if overturning_capacity_kn_m is not None:
        ot_ratio = comb_moment / overturning_capacity_kn_m
        worst = max(worst, ot_ratio)
        if ot_ratio > 1.0:
            critical.append({
                "zone": "overturning",
                "severity": "ultimate",
                "utilization": ot_ratio,
                "combined_moment_kn_m": round(comb_moment, 3),
                "capacity_kn_m": overturning_capacity_kn_m,
            })

    warnings = [] if assessed else ["Wind-only score. Supply surge.shear_capacity_kn to assess base shear."]
    if fos_overturning is not None and fos_overturning < 1.5:
        warnings.append(
            f"Indicative overturning factor of safety ({fos_overturning:.2f}) is below 1.5; check foundation anchorage."
        )

    return {
        "resilience_score": round(100 * max(0, 1 - worst), 2),
        "critical_zones": sorted(critical, key=lambda item: -item["utilization"]),
        "surge_assessed": assessed,
        "overturning_assessed": overturning_assessed,
        "overturning": {
            "wind_moment_kn_m": round(float(w_ot.get("total_overturning_moment_kn_m", 0.0)), 3),
            "surge_moment_kn_m": round(float(s_ot.get("total_overturning_moment_kn_m", 0.0)), 3),
            "combined_moment_x_kn_m": round(comb_mx, 3),
            "combined_moment_y_kn_m": round(comb_my, 3),
            "combined_moment_kn_m": round(comb_moment, 3),
            "estimated_dead_weight_kn": dead_weight_kn,
            "estimated_restoring_moment_kn_m": restoring_moment_kn_m,
            "factor_of_safety": fos_overturning,
        },
        "material_summary": {
            "glass": {"id": glass_mat["id"], "name": glass_mat["name"], "ultimate_kpa": glass_mat["ultimate_kpa"]},
            "roof": {"id": roof_mat["id"], "name": roof_mat["name"], "ultimate_kpa": roof_mat["ultimate_kpa"]},
            "structure": {"id": struct_mat["id"], "name": struct_mat["name"], "coastal_rated": struct_mat["coastal_rated"]},
            "estimated_cost_index_usd": cost_index_usd,
        },
        "warnings": warnings,
    }
