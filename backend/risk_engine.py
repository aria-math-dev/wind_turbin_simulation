"""Unified risk engine evaluating envelope pressures, combined 3D base shear, and overturning moments."""

from typing import Any

import numpy as np
from pydantic import Field, field_validator

from .geometry import Inputs
from .materials import MATERIALS_DB


class Materials(Inputs):
    glass: str = Field("annealed_6mm", min_length=2, max_length=64)
    roof: str = Field("corrugated_metal_standard_screws", min_length=2, max_length=64)

    @field_validator("glass")
    @classmethod
    def check_glass(cls, value: str) -> str:
        if not MATERIALS_DB.exists("glass_facades", value):
            raise ValueError(f"Unknown glass material '{value}'")
        return value

    @field_validator("roof")
    @classmethod
    def check_roof(cls, value: str) -> str:
        if not MATERIALS_DB.exists("roof_panels", value):
            raise ValueError(f"Unknown roof material '{value}'")
        return value


def _risk_rating(score: float) -> str:
    if score >= 75.0:
        return "low"
    if score >= 50.0:
        return "moderate"
    if score >= 25.0:
        return "high"
    return "critical"


def _recommendations(wind: dict, surge: dict, critical: list[dict], building: Any | None) -> list[str]:
    recs: list[str] = []
    zones = {item["zone"] for item in critical}
    if wind.get("breached"):
        recs.append("Upgrade windward glazing to cyclone-rated laminated IGU (>=12 mm) to prevent internal pressurization breach.")
    if "roof_corner" in zones or "roof_edge" in zones:
        recs.append("Add >=10% corner chamfering, hip roof geometry (~30 deg), or cyclone-rated roof fasteners to cut edge/corner suction.")
    if "wall_corner" in zones:
        recs.append("Apply corner chamfering/rounding (c/B = 0.10-0.15) and reinforce Zone 5 corner cladding mullions.")
    if surge.get("hydrostatic_kn", 0.0) > 0.0:
        recs.append("Elevate superstructure on circular RCC stilts above design surge depth to eliminate hydrostatic wall load.")
    if any(item["zone"] == "overturning" for item in critical):
        recs.append("Increase foundation overturning resistance (deeper coastal piles, base widening, or aerodynamic tapering).")
    if building is not None and building.stilt_height > 0 and getattr(building, "stilt_shape", "square") == "square" and surge.get("base_shear_kn", 0.0) > 0:
        recs.append("Switch square stilt columns to circular coastal piles to reduce hydrodynamic drag coefficient from 2.0 to 1.2.")
    return recs


def evaluate(
    wind: dict,
    surge: dict,
    materials: Materials,
    capacity: float | None,
    moment_capacity: float | None = None,
    building: Any | None = None,
):
    critical: list[dict] = []
    warnings = [
        "Educational estimates only. The score measures modelled capacity margins, not survival probability. "
        "Generic thresholds, combined loads and mitigation factors are unverified for a specific building. "
        "Connections, foundations, scour and full structural load paths are not assessed.",
        "Flow and inundation are illustrative. The flat-bed grid may miss thin columns. "
        "Global wind actions use external pressures only, separately from local cladding peaks.",
    ]
    if not wind.get("solver_diagnostics", {}).get("converged", True):
        warnings.append("Flow diagnostics exceed the residual or divergence target. Treat streamlines as illustrative.")
    if not surge.get("grid", {}).get("solver_diagnostics", {}).get("stable", True):
        warnings.append("The water solver stopped early. Do not interpret this inundation grid.")
    worst = 0.0

    for surface in wind["surfaces"]:
        roof = surface["zone"].startswith("roof")
        limits = (MATERIALS_DB.get("roof_panels", materials.roof) if roof
                  else MATERIALS_DB.get("glass_facades", materials.glass))
        load = abs(surface["pressure_kpa"])
        ratio = load / limits["ultimate_kpa"]
        worst = max(worst, ratio)
        if load > limits["onset_kpa"]:
            critical.append({
                **surface,
                "severity": "ultimate" if ratio > 1.0 else "onset",
                "utilization": round(float(ratio), 4),
                "ultimate_kpa": limits["ultimate_kpa"],
            })

    # Surge base shear check (backward compatible with existing capacity parameter).
    surge_shear = float(surge["base_shear_kn"])
    assessed = capacity is not None or surge_shear == 0.0
    if capacity is not None:
        ratio = surge_shear / capacity
        worst = max(worst, ratio)
        if ratio > 1.0:
            critical.append({
                "zone": "base",
                "severity": "ultimate",
                "utilization": round(float(ratio), 4),
                "base_shear_kn": round(surge_shear, 3),
                "capacity_kn": capacity,
            })
    elif surge_shear > 0.0:
        warnings.append("Wind-only score. Supply surge.shear_capacity_kn to assess base shear.")

    # Combined 3D vector structural forces and overturning moments (wind + surge).
    fw = np.asarray(wind.get("force_vector_kn", [0.0, 0.0, 0.0]), dtype=float)
    fs = np.asarray(surge.get("force_vector_kn", [0.0, 0.0, 0.0]), dtype=float)
    mw = np.asarray(wind.get("moment_vector_kn_m", [0.0, 0.0, 0.0]), dtype=float)
    ms = np.asarray(surge.get("moment_vector_kn_m", [0.0, 0.0, 0.0]), dtype=float)
    f_comb = fw + fs
    m_comb = mw + ms

    combined_shear_kn = float(np.hypot(f_comb[0], f_comb[1]))
    combined_moment_kn_m = float(np.hypot(m_comb[0], m_comb[1]))
    wind_moment_kn_m = float(wind.get("overturning_moment_kn_m", 0.0))
    surge_moment_kn_m = float(surge.get("overturning_moment_kn_m", 0.0))

    moment_assessed = moment_capacity is not None
    if not moment_assessed and combined_moment_kn_m > 0:
        warnings.append("Overturning capacity is unspecified. The score excludes moment demand.")
    if moment_capacity is not None:
        m_ratio = combined_moment_kn_m / moment_capacity
        worst = max(worst, m_ratio)
        if m_ratio > 0.8:
            critical.append({
                "zone": "overturning",
                "severity": "ultimate" if m_ratio > 1.0 else "onset",
                "utilization": round(float(m_ratio), 4),
                "overturning_moment_kn_m": round(combined_moment_kn_m, 3),
                "capacity_kn_m": moment_capacity,
            })

    # Optional gravity restoring moment & overturning factor of safety if dead_load_kpa is supplied.
    overturning_fos = None
    restoring_moment_kn_m = None
    if building is not None and getattr(building, "dead_load_kpa", None):
        plan_area = building.width * building.depth
        n_floors = max(1.0, round(building.height / 3.5))
        dead_weight_kn = float(building.dead_load_kpa) * plan_area * n_floors
        net_down_kn = max(0.0, dead_weight_kn - float(wind.get("uplift_force_kn", 0.0)) - float(surge.get("buoyancy_kn", 0.0)))
        half_base = 0.5 * min(building.width, building.depth)
        restoring_moment_kn_m = round(net_down_kn * half_base, 3)
        if combined_moment_kn_m > 1e-6:
            overturning_fos = round(restoring_moment_kn_m / combined_moment_kn_m, 3)
        else:
            warnings.append("Overturning factor is undefined at zero overturning demand.")

    score = round(100.0 * max(0.0, 1.0 - worst), 2)
    return {
        "resilience_score": score,
        "risk_rating": _risk_rating(score),
        "critical_zones": sorted(critical, key=lambda item: -item["utilization"]),
        "surge_assessed": assessed,
        "moment_assessed": moment_assessed,
        "warnings": warnings,
        "recommendations": _recommendations(wind, surge, critical, building),
        "structural_summary": {
            "wind_base_shear_kn": round(float(wind.get("base_shear_kn", 0.0)), 3),
            "surge_base_shear_kn": round(surge_shear, 3),
            "combined_base_shear_kn": round(combined_shear_kn, 3),
            "wind_overturning_moment_kn_m": round(wind_moment_kn_m, 3),
            "surge_overturning_moment_kn_m": round(surge_moment_kn_m, 3),
            "combined_overturning_moment_kn_m": round(combined_moment_kn_m, 3),
            "restoring_moment_kn_m": restoring_moment_kn_m,
            "overturning_safety_factor": overturning_fos,
            "combined_uplift_and_buoyancy_kn": round(float(wind.get("uplift_force_kn", 0.0) + surge.get("buoyancy_kn", 0.0)), 3),
        },
    }
