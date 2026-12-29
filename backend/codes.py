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


def factor(building, column):
    value = interpolate(MIT["corner_chamfer_by_ratio_c_over_B"], "ratio",
                        building.corner_chamfer / building.width, column)
    if column != "surge":
        value *= interpolate(MIT["tapering_by_ratio_tau"], "tau", building.taper_ratio, column)
        roofs = MIT["roof_geometry"]
        table = [roofs[k][column] for k in
                 ("flat_0deg", "gable_15deg", "gable_30deg", "gable_45deg")]
        value *= np.interp(building.roof_pitch, [0, 15, 30, 45], table)
        if building.stilt_height and column != "corner_suction":
            value *= MIT["stilts_elevated_base"]["square_rcc_stilts"][column]
    return float(max(value, MIT["combined_floor"]))
