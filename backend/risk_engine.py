from typing import Literal

from .codes import LIMITS
from .geometry import Inputs


class Materials(Inputs):
    glass: Literal["annealed_6mm", "tempered_curtain_wall_8_10mm",
                   "cyclone_laminated_igu_12mm_plus"] = "annealed_6mm"
    roof: Literal["corrugated_metal_standard_screws", "standing_seam_cyclone_clips",
                  "tiles_unclipped", "tiles_mechanically_fastened",
                  "rcc_slab_cast_in_situ"] = "corrugated_metal_standard_screws"


def evaluate(wind, surge, materials, capacity):
    critical = []
    worst = 0.0
    for surface in wind["surfaces"]:
        roof = surface["zone"].startswith("roof")
        limits = (LIMITS["roof_panels"][materials.roof] if roof
                  else LIMITS["glass_facades"][materials.glass])
        load = abs(surface["pressure_kpa"])
        ratio = load / limits["ultimate_kpa"]
        worst = max(worst, ratio)
        if load > limits["onset_kpa"]:
            critical.append({**surface, "severity": "ultimate" if ratio > 1 else "onset",
                             "utilization": ratio, "ultimate_kpa": limits["ultimate_kpa"]})
    shear = surge["base_shear_kn"]
    assessed = capacity is not None or shear == 0
    if capacity is not None:
        ratio = shear / capacity
        worst = max(worst, ratio)
        if ratio > 1:
            critical.append({"zone": "base", "severity": "ultimate", "utilization": ratio,
                             "base_shear_kn": shear, "capacity_kn": capacity})
    return {"resilience_score": round(100 * max(0, 1 - worst), 2),
            "critical_zones": sorted(critical, key=lambda item: -item["utilization"]),
            "surge_assessed": assessed,
            "warnings": [] if assessed else ["Wind-only score. Supply surge.shear_capacity_kn to assess base shear."]}
