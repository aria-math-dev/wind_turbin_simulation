import json
from pathlib import Path


def test_codes_schema():
    root = Path(__file__).resolve().parents[2]
    codes = json.loads((root / "config/building_codes.json").read_text(encoding="utf-8"))
    assert codes["schema_version"] == "1.0.0"
    assert codes["units"]["pressure"] == "kPa"
    assert codes["units"]["force"] == "kN"

    mat_db = json.loads((root / "config/materials_db.json").read_text(encoding="utf-8"))
    assert mat_db["schema_version"] == "1.0.0"
    # Every material in building_codes.json must exist in materials_db.json with matching thresholds
    for cat in ("glass_facades", "roof_panels"):
        for mat_id, spec in codes["failure_thresholds_kpa"][cat].items():
            assert mat_id in mat_db[cat]
            assert mat_db[cat][mat_id]["onset_kpa"] == spec["onset_kpa"]
            assert mat_db[cat][mat_id]["ultimate_kpa"] == spec["ultimate_kpa"]
