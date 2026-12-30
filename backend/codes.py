import json
from pathlib import Path

import numpy as np

CODES = json.loads((Path(__file__).resolve().parents[1] / "config/building_codes.json")
                   .read_text(encoding="utf-8"))
PHYS = CODES["physical_constants"]
CP = CODES["pressure_coefficients_cp"]
MIT = CODES["mitigation_multipliers"]
LIMITS = CODES["failure_thresholds_kpa"]


def interpolate(rows, key, value, column):
    return float(np.interp(value, [r[key] for r in rows], [r[column] for r in rows]))


def roof_multiplier(building, column):
    roofs = MIT["roof_geometry"]
    roof_type = getattr(building, "roof_type", "gable")
    if roof_type == "flat_parapet" and building.roof_pitch <= 10:
        return float(roofs["flat_with_parapet"][column])
    if roof_type == "hip" and building.roof_pitch > 10:
        # Interpolate smoothly from flat_0deg to hip_30deg (and hold/blend above 30 deg).
        return float(np.interp(
            building.roof_pitch,
            [0, 30, 45],
            [roofs["flat_0deg"][column], roofs["hip_30deg"][column], roofs["hip_30deg"][column]],
        ))
    table = [roofs[k][column] for k in
             ("flat_0deg", "gable_15deg", "gable_30deg", "gable_45deg")]
    return float(np.interp(building.roof_pitch, [0, 15, 30, 45], table))


def factor(building, column, include_roof_geometry=True):
    value = interpolate(MIT["corner_chamfer_by_ratio_c_over_B"], "ratio",
                        building.corner_chamfer / building.width, column)
    if column != "surge":
        value *= interpolate(MIT["tapering_by_ratio_tau"], "tau", building.taper_ratio, column)
        if include_roof_geometry:
            value *= roof_multiplier(building, column)
        if building.stilt_height and column != "corner_suction":
            stilt_key = ("circular_rcc_stilts"
                         if getattr(building, "stilt_shape", "square") == "circular"
                         else "square_rcc_stilts")
            value *= MIT["stilts_elevated_base"][stilt_key][column]
    return float(max(value, MIT["combined_floor"]))
