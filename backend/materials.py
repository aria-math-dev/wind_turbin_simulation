"""Material database service backed by config/materials_db.json with runtime registration."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MaterialCategory = Literal["glass_facades", "roof_panels", "structural_systems"]

_DB_PATH = Path(__file__).resolve().parents[1] / "config/materials_db.json"


class CustomMaterialRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    category: MaterialCategory
    material_id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_]*$")
    name: str = Field(min_length=2, max_length=120)
    onset_kpa: float | None = Field(None, gt=0, le=50)
    ultimate_kpa: float | None = Field(None, gt=0, le=100)
    triggers_internal_breach: bool | None = None
    dead_load_kpa: float | None = Field(None, ge=0, le=50)
    weight_kg_m2: float | None = Field(None, ge=0, le=500)
    cost_per_m2_usd: float | None = Field(None, ge=0, le=10000)
    stilt_shape: Literal["square", "circular"] | None = None
    drag_coeff_cdw: float | None = Field(None, gt=0, le=3.0)
    breaking_wave_cdb: float | None = Field(None, gt=0, le=4.0)
    shear_capacity_per_col_kn: float | None = Field(None, gt=0)
    moment_capacity_per_col_kn_m: float | None = Field(None, gt=0)
    unit_weight_kn_m3: float | None = Field(None, gt=0)
    cost_per_col_m_usd: float | None = Field(None, ge=0)
    code_ref: str = Field("Custom project specification", max_length=120)
    recommended_for: str = Field("Project-specific application", max_length=200)

    @model_validator(mode="after")
    def validate_by_category(self):
        if self.category in ("glass_facades", "roof_panels"):
            if self.onset_kpa is None or self.ultimate_kpa is None:
                raise ValueError("glass_facades and roof_panels require onset_kpa and ultimate_kpa")
            if self.onset_kpa > self.ultimate_kpa:
                raise ValueError("onset_kpa must be less than or equal to ultimate_kpa")
        else:
            if self.drag_coeff_cdw is None or self.breaking_wave_cdb is None:
                raise ValueError("structural_systems require drag_coeff_cdw and breaking_wave_cdb")
        return self


class MaterialDatabase:
    def __init__(self, path: Path = _DB_PATH):
        self._path = path
        self._lock = Lock()
        self._base = json.loads(path.read_text(encoding="utf-8"))
        self._data = copy.deepcopy(self._base)

    def reset(self) -> None:
        with self._lock:
            self._data = copy.deepcopy(self._base)

    def list_all(self, category: MaterialCategory | None = None) -> dict:
        with self._lock:
            if category is not None:
                return {
                    "schema_version": self._data["schema_version"],
                    "category": category,
                    "materials": copy.deepcopy(self._data[category]),
                }
            return copy.deepcopy(self._data)

    def get(self, category: MaterialCategory, material_id: str) -> dict:
        with self._lock:
            table = self._data.get(category, {})
            if material_id not in table:
                raise KeyError(f"Unknown material '{material_id}' in category '{category}'")
            return copy.deepcopy(table[material_id])

    def exists(self, category: MaterialCategory, material_id: str) -> bool:
        with self._lock:
            return material_id in self._data.get(category, {})

    def register(self, item: CustomMaterialRequest) -> dict:
        entry = item.model_dump(exclude={"category", "material_id"}, exclude_none=True)
        if item.category == "glass_facades" and "triggers_internal_breach" not in entry:
            entry["triggers_internal_breach"] = True
        entry["custom"] = True
        with self._lock:
            self._data[item.category][item.material_id] = entry
            return {"category": item.category, "material_id": item.material_id, **copy.deepcopy(entry)}

    def estimate_envelope_cost_usd(self, building, glass_id: str, roof_id: str) -> float:
        glass = self.get("glass_facades", glass_id)
        roof = self.get("roof_panels", roof_id)
        perimeter_avg = 2.0 * (building.width + building.depth) * (1.0 - 0.5 * building.taper_ratio)
        facade_area = perimeter_avg * building.height
        scale_top = 1.0 - building.taper_ratio
        roof_plan_area = (building.width * scale_top) * (building.depth * scale_top)
        cos_pitch = max(0.25, float(__import__("math").cos(__import__("math").radians(building.roof_pitch))))
        roof_area = roof_plan_area / cos_pitch
        stilt_cost = 0.0
        if building.stilt_height > 0:
            sys_key = "rcc_circular_pile" if getattr(building, "stilt_shape", "square") == "circular" else "rcc_square_column"
            col = self.get("structural_systems", sys_key)
            stilt_count = getattr(building, "stilt_count", 4)
            stilt_cost = stilt_count * building.stilt_height * col.get("cost_per_col_m_usd", 280.0)
        total = (
            facade_area * glass.get("cost_per_m2_usd", 150.0)
            + roof_area * roof.get("cost_per_m2_usd", 100.0)
            + stilt_cost
        )
        return round(float(total), 2)


MATERIALS_DB = MaterialDatabase()
