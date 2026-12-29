import json
from pathlib import Path


def test_codes_schema():
    path = Path(__file__).resolve().parents[2] / "config/building_codes.json"
    codes = json.loads(path.read_text(encoding="utf-8"))
    assert codes["schema_version"] == "1.0.0"
    assert codes["units"]["pressure"] == "kPa"
    assert codes["units"]["force"] == "kN"
