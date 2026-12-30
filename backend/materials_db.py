"""Building material database for glazing, roof assemblies, and structural framing systems."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .codes import LIMITS

MaterialCategory = Literal["glass_facades", "roof_panels", "structural_systems"]

# Built-in engineering catalog aligned with config/building_codes.json and IS 875 / ASCE 7 / FEMA P-55.
_BUILTIN_MATERIALS: dict[str, dict[str, dict[str, Any]]] = {
    "glass_facades": {
        "annealed_6mm": {
            "id": "annealed_6mm",
            "category": "glass_facades",
            "name": "Standard Annealed Single-Pane Glass (6 mm)",
            "onset_kpa": LIMITS["glass_facades"]["annealed_6mm"]["onset_kpa"],
            "ultimate_kpa": LIMITS["glass_facades"]["annealed_6mm"]["ultimate_kpa"],
            "triggers_internal_breach": True,
            "thickness_mm": 6.0,
            "density_kg_m3": 2500.0,
            "areal_mass_kg_m2": 15.0,
            "elastic_modulus_gpa": 70.0,
            "coastal_rated": False,
            "cost_index_usd_m2": 65.0,
            "embodied_carbon_kgco2e_m2": 18.5,
            "standard_ref": "IS 875 (Part 3):2015 / ASTM E1300",
            "notes": "Brittle fracture mode; high risk of windward envelope breach under cyclonic gusts.",
            "is_builtin": True,
        },
        "tempered_curtain_wall_8_10mm": {
            "id": "tempered_curtain_wall_8_10mm",
            "category": "glass_facades",
            "name": "Tempered / Toughened Curtain Wall (8-10 mm)",
            "onset_kpa": LIMITS["glass_facades"]["tempered_curtain_wall_8_10mm"]["onset_kpa"],
            "ultimate_kpa": LIMITS["glass_facades"]["tempered_curtain_wall_8_10mm"]["ultimate_kpa"],
            "triggers_internal_breach": True,
            "thickness_mm": 10.0,
            "density_kg_m3": 2500.0,
            "areal_mass_kg_m2": 25.0,
            "elastic_modulus_gpa": 70.0,
            "coastal_rated": False,
            "cost_index_usd_m2": 120.0,
            "embodied_carbon_kgco2e_m2": 32.0,
            "standard_ref": "IS 2553 / ASTM E1300",
            "notes": "Higher bending strength than annealed glass; shatters into granular fragments upon overload.",
            "is_builtin": True,
        },
        "cyclone_laminated_igu_12mm_plus": {
            "id": "cyclone_laminated_igu_12mm_plus",
            "category": "glass_facades",
            "name": "Cyclone-Rated Laminated IGU (>=12 mm SGP/PVB)",
            "onset_kpa": LIMITS["glass_facades"]["cyclone_laminated_igu_12mm_plus"]["onset_kpa"],
            "ultimate_kpa": LIMITS["glass_facades"]["cyclone_laminated_igu_12mm_plus"]["ultimate_kpa"],
            "triggers_internal_breach": True,
            "thickness_mm": 13.5,
            "density_kg_m3": 2500.0,
            "areal_mass_kg_m2": 34.0,
            "elastic_modulus_gpa": 72.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 240.0,
            "embodied_carbon_kgco2e_m2": 48.0,
            "standard_ref": "ASCE 7-22 Wind-Borne Debris / ASTM E1996",
            "notes": "Interlayer retains broken glass under cyclic gusts, preventing internal pressurization breach.",
            "is_builtin": True,
        },
        "double_glazed_tempered_16mm": {
            "id": "double_glazed_tempered_16mm",
            "category": "glass_facades",
            "name": "Double-Glazed Tempered Unit (16 mm composite)",
            "onset_kpa": 3.2,
            "ultimate_kpa": 4.8,
            "triggers_internal_breach": True,
            "thickness_mm": 16.0,
            "density_kg_m3": 2500.0,
            "areal_mass_kg_m2": 40.0,
            "elastic_modulus_gpa": 70.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 185.0,
            "embodied_carbon_kgco2e_m2": 44.0,
            "standard_ref": "EN 1279 / ASTM E1300",
            "notes": "Balanced thermal and wind-load performance for moderate coastal exposures.",
            "is_builtin": True,
        },
        "polycarbonate_impact_shield": {
            "id": "polycarbonate_impact_shield",
            "category": "glass_facades",
            "name": "Multiwall Impact-Rated Polycarbonate Glazing",
            "onset_kpa": 4.5,
            "ultimate_kpa": 6.8,
            "triggers_internal_breach": True,
            "thickness_mm": 16.0,
            "density_kg_m3": 1200.0,
            "areal_mass_kg_m2": 12.0,
            "elastic_modulus_gpa": 2.4,
            "coastal_rated": True,
            "cost_index_usd_m2": 210.0,
            "embodied_carbon_kgco2e_m2": 36.0,
            "standard_ref": "ASTM E1886 / FEMA P-361",
            "notes": "High ductility and debris impact resistance for emergency shelters.",
            "is_builtin": True,
        },
    },
    "roof_panels": {
        "corrugated_metal_standard_screws": {
            "id": "corrugated_metal_standard_screws",
            "category": "roof_panels",
            "name": "Corrugated GI / Light-Gauge Metal (Standard Screws)",
            "onset_kpa": LIMITS["roof_panels"]["corrugated_metal_standard_screws"]["onset_kpa"],
            "ultimate_kpa": LIMITS["roof_panels"]["corrugated_metal_standard_screws"]["ultimate_kpa"],
            "dead_load_kpa": 0.12,
            "density_kg_m3": 7850.0,
            "coastal_rated": False,
            "cost_index_usd_m2": 38.0,
            "embodied_carbon_kgco2e_m2": 24.0,
            "standard_ref": "IS 875 (Part 3):2015",
            "notes": "Vulnerable to fastener pull-through at roof corners and windward eaves.",
            "is_builtin": True,
        },
        "standing_seam_cyclone_clips": {
            "id": "standing_seam_cyclone_clips",
            "category": "roof_panels",
            "name": "Standing-Seam Metal Panel (Cyclone Clips)",
            "onset_kpa": LIMITS["roof_panels"]["standing_seam_cyclone_clips"]["onset_kpa"],
            "ultimate_kpa": LIMITS["roof_panels"]["standing_seam_cyclone_clips"]["ultimate_kpa"],
            "dead_load_kpa": 0.18,
            "density_kg_m3": 7850.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 82.0,
            "embodied_carbon_kgco2e_m2": 34.0,
            "standard_ref": "ASCE 7-22 / FM 4471",
            "notes": "Concealed cyclone-rated clips resist cyclic uplift and corner vortex suction.",
            "is_builtin": True,
        },
        "tiles_unclipped": {
            "id": "tiles_unclipped",
            "category": "roof_panels",
            "name": "Clay / Concrete Roof Tiles (Unclipped)",
            "onset_kpa": LIMITS["roof_panels"]["tiles_unclipped"]["onset_kpa"],
            "ultimate_kpa": LIMITS["roof_panels"]["tiles_unclipped"]["ultimate_kpa"],
            "dead_load_kpa": 0.55,
            "density_kg_m3": 2100.0,
            "coastal_rated": False,
            "cost_index_usd_m2": 45.0,
            "embodied_carbon_kgco2e_m2": 19.0,
            "standard_ref": "IS 875 (Part 3):2015",
            "notes": "Not recommended in cyclonic zones; unclipped tiles become windborne missiles.",
            "is_builtin": True,
        },
        "tiles_mechanically_fastened": {
            "id": "tiles_mechanically_fastened",
            "category": "roof_panels",
            "name": "Clay / Concrete Roof Tiles (Mechanically Fastened)",
            "onset_kpa": LIMITS["roof_panels"]["tiles_mechanically_fastened"]["onset_kpa"],
            "ultimate_kpa": LIMITS["roof_panels"]["tiles_mechanically_fastened"]["ultimate_kpa"],
            "dead_load_kpa": 0.60,
            "density_kg_m3": 2100.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 68.0,
            "embodied_carbon_kgco2e_m2": 22.0,
            "standard_ref": "FEMA P-55 / FRSA-TRI",
            "notes": "Stainless steel storm clips and double-screwed perimeter tiles improve uplift capacity.",
            "is_builtin": True,
        },
        "rcc_slab_cast_in_situ": {
            "id": "rcc_slab_cast_in_situ",
            "category": "roof_panels",
            "name": "Cast-in-Situ RCC Roof Slab (150 mm)",
            "onset_kpa": LIMITS["roof_panels"]["rcc_slab_cast_in_situ"]["onset_kpa"],
            "ultimate_kpa": LIMITS["roof_panels"]["rcc_slab_cast_in_situ"]["ultimate_kpa"],
            "dead_load_kpa": LIMITS["roof_panels"]["rcc_slab_cast_in_situ"]["typical_dead_load_kpa"],
            "density_kg_m3": 2500.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 135.0,
            "embodied_carbon_kgco2e_m2": 72.0,
            "standard_ref": "IS 456:2000 / ACI 318",
            "notes": "High dead-load ballast and monolithic slab action provide superior cyclone uplift resistance.",
            "is_builtin": True,
        },
        "insulated_sandwich_panel_cyclone": {
            "id": "insulated_sandwich_panel_cyclone",
            "category": "roof_panels",
            "name": "PIR Insulated Metal Sandwich Panel (Cyclone Fastened)",
            "onset_kpa": 3.0,
            "ultimate_kpa": 4.6,
            "dead_load_kpa": 0.25,
            "density_kg_m3": 650.0,
            "coastal_rated": True,
            "cost_index_usd_m2": 105.0,
            "embodied_carbon_kgco2e_m2": 41.0,
            "standard_ref": "FM 4471 / EN 14509",
            "notes": "High composite bending stiffness with thermal insulation for coastal industrial buildings.",
            "is_builtin": True,
        },
    },
    "structural_systems": {
        "rcc_m25_frame": {
            "id": "rcc_m25_frame",
            "category": "structural_systems",
            "name": "Reinforced Concrete Frame (M25 / Fe500)",
            "dead_load_per_floor_kpa": 7.5,
            "typical_story_height_m": 3.5,
            "density_kg_m3": 2500.0,
            "strength_mpa": 25.0,
            "elastic_modulus_gpa": 25.0,
            "damping_ratio": 0.05,
            "coastal_rated": False,
            "corrosion_resistance": "moderate",
            "cost_index_usd_m2": 280.0,
            "embodied_carbon_kgco2e_m2": 210.0,
            "standard_ref": "IS 456:2000",
            "notes": "Standard inland/moderate-exposure reinforced concrete moment frame.",
            "is_builtin": True,
        },
        "rcc_m40_coastal_grade": {
            "id": "rcc_m40_coastal_grade",
            "category": "structural_systems",
            "name": "Coastal-Grade Reinforced Concrete Frame (M40 / Epoxy Rebar)",
            "dead_load_per_floor_kpa": 8.2,
            "typical_story_height_m": 3.5,
            "density_kg_m3": 2550.0,
            "strength_mpa": 40.0,
            "elastic_modulus_gpa": 31.6,
            "damping_ratio": 0.05,
            "coastal_rated": True,
            "corrosion_resistance": "high",
            "cost_index_usd_m2": 360.0,
            "embodied_carbon_kgco2e_m2": 255.0,
            "standard_ref": "IS 456 Severe Exposure / FEMA P-55",
            "notes": "Low w/c ratio concrete with 50 mm cover for chloride-rich coastal storm-surge zones.",
            "is_builtin": True,
        },
        "structural_steel_fe410": {
            "id": "structural_steel_fe410",
            "category": "structural_systems",
            "name": "Structural Carbon Steel Frame (Fe410 / ASTM A36)",
            "dead_load_per_floor_kpa": 5.0,
            "typical_story_height_m": 4.0,
            "density_kg_m3": 7850.0,
            "strength_mpa": 250.0,
            "elastic_modulus_gpa": 200.0,
            "damping_ratio": 0.02,
            "coastal_rated": False,
            "corrosion_resistance": "low",
            "cost_index_usd_m2": 340.0,
            "embodied_carbon_kgco2e_m2": 240.0,
            "standard_ref": "IS 800:2007 / AISC 360",
            "notes": "Lightweight frame; lower dead-load restoring moment against overturning; requires marine coating on coast.",
            "is_builtin": True,
        },
        "coastal_duplex_steel_frame": {
            "id": "coastal_duplex_steel_frame",
            "category": "structural_systems",
            "name": "Marine-Grade Coated / Duplex Steel Frame",
            "dead_load_per_floor_kpa": 5.4,
            "typical_story_height_m": 4.0,
            "density_kg_m3": 7850.0,
            "strength_mpa": 450.0,
            "elastic_modulus_gpa": 200.0,
            "damping_ratio": 0.02,
            "coastal_rated": True,
            "corrosion_resistance": "very_high",
            "cost_index_usd_m2": 490.0,
            "embodied_carbon_kgco2e_m2": 285.0,
            "standard_ref": "ISO 12944 C5-M / AISC 360",
            "notes": "High strength-to-weight ratio with marine-grade corrosion protection.",
            "is_builtin": True,
        },
        "masonry_unreinforced_brick": {
            "id": "masonry_unreinforced_brick",
            "category": "structural_systems",
            "name": "Unreinforced Masonry Load-Bearing Walls",
            "dead_load_per_floor_kpa": 8.5,
            "typical_story_height_m": 3.0,
            "density_kg_m3": 1920.0,
            "strength_mpa": 5.0,
            "elastic_modulus_gpa": 5.5,
            "damping_ratio": 0.05,
            "coastal_rated": False,
            "corrosion_resistance": "moderate",
            "cost_index_usd_m2": 195.0,
            "embodied_carbon_kgco2e_m2": 160.0,
            "standard_ref": "IS 1905",
            "notes": "High gravity weight but poor tensile/out-of-plane resistance under storm surge.",
            "is_builtin": True,
        },
        "composite_timber_glulam": {
            "id": "composite_timber_glulam",
            "category": "structural_systems",
            "name": "Engineered Glulam / CLT Timber System",
            "dead_load_per_floor_kpa": 3.8,
            "typical_story_height_m": 3.5,
            "density_kg_m3": 520.0,
            "strength_mpa": 32.0,
            "elastic_modulus_gpa": 12.6,
            "damping_ratio": 0.03,
            "coastal_rated": False,
            "corrosion_resistance": "moderate",
            "cost_index_usd_m2": 325.0,
            "embodied_carbon_kgco2e_m2": 85.0,
            "standard_ref": "Eurocode 5 / NDS",
            "notes": "Low embodied carbon; requires positive hold-down anchorage due to low dead weight.",
            "is_builtin": True,
        },
    },
}

# Runtime custom materials cache (backed by SQLite when storage is initialized).
_CUSTOM_MATERIALS: dict[str, dict[str, dict[str, Any]]] = {
    "glass_facades": {},
    "roof_panels": {},
    "structural_systems": {},
}


class CustomMaterialCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_\-]*$")
    category: MaterialCategory
    name: str = Field(..., min_length=2, max_length=120)
    onset_kpa: float | None = Field(None, gt=0, le=100)
    ultimate_kpa: float | None = Field(None, gt=0, le=150)
    triggers_internal_breach: bool = True
    dead_load_kpa: float | None = Field(None, ge=0, le=50)
    dead_load_per_floor_kpa: float | None = Field(None, gt=0, le=50)
    typical_story_height_m: float = Field(3.5, ge=2.0, le=10.0)
    density_kg_m3: float = Field(2500.0, gt=0, le=20000)
    strength_mpa: float | None = Field(None, gt=0, le=2000)
    elastic_modulus_gpa: float | None = Field(None, gt=0, le=500)
    coastal_rated: bool = False
    cost_index_usd_m2: float = Field(100.0, ge=0, le=10000)
    embodied_carbon_kgco2e_m2: float = Field(50.0, ge=0, le=5000)
    standard_ref: str = Field("Custom Engineering Spec", max_length=120)
    notes: str = Field("", max_length=500)


def reset_custom_materials() -> None:
    for bucket in _CUSTOM_MATERIALS.values():
        bucket.clear()


def load_custom_material_record(record: dict[str, Any]) -> None:
    category = record["category"]
    if category in _CUSTOM_MATERIALS:
        _CUSTOM_MATERIALS[category][record["id"]] = deepcopy(record)


def register_custom_material(payload: CustomMaterialCreate) -> dict[str, Any]:
    cat = payload.category
    if payload.id in _BUILTIN_MATERIALS[cat]:
        raise ValueError(f"Cannot overwrite built-in material '{payload.id}' in '{cat}'")
    if cat in ("glass_facades", "roof_panels"):
        if payload.onset_kpa is None or payload.ultimate_kpa is None:
            raise ValueError(f"'{cat}' materials require both onset_kpa and ultimate_kpa")
        if payload.onset_kpa > payload.ultimate_kpa:
            raise ValueError("onset_kpa must be <= ultimate_kpa")
    if cat == "structural_systems" and payload.dead_load_per_floor_kpa is None:
        raise ValueError("'structural_systems' materials require dead_load_per_floor_kpa")
    record = payload.model_dump()
    record["is_builtin"] = False
    _CUSTOM_MATERIALS[cat][payload.id] = deepcopy(record)
    return deepcopy(record)


def get_material(category: str, material_id: str) -> dict[str, Any]:
    if category not in _BUILTIN_MATERIALS:
        raise KeyError(f"Unknown material category: {category}")
    if material_id in _CUSTOM_MATERIALS[category]:
        return deepcopy(_CUSTOM_MATERIALS[category][material_id])
    if material_id in _BUILTIN_MATERIALS[category]:
        return deepcopy(_BUILTIN_MATERIALS[category][material_id])
    raise KeyError(f"Unknown material '{material_id}' in category '{category}'")


def has_material(category: str, material_id: str) -> bool:
    return (
        category in _BUILTIN_MATERIALS
        and (material_id in _BUILTIN_MATERIALS[category] or material_id in _CUSTOM_MATERIALS[category])
    )


def list_materials(
    category: str | None = None,
    min_ultimate_kpa: float | None = None,
    coastal_rated: bool | None = None,
) -> dict[str, list[dict[str, Any]]]:
    categories = [category] if category else list(_BUILTIN_MATERIALS.keys())
    result: dict[str, list[dict[str, Any]]] = {}
    for cat in categories:
        if cat not in _BUILTIN_MATERIALS:
            raise KeyError(f"Unknown material category: {cat}")
        combined = {**_BUILTIN_MATERIALS[cat], **_CUSTOM_MATERIALS[cat]}
        items = []
        for item in combined.values():
            if coastal_rated is not None and bool(item.get("coastal_rated")) != coastal_rated:
                continue
            if min_ultimate_kpa is not None:
                ult = item.get("ultimate_kpa")
                if ult is None or ult < min_ultimate_kpa:
                    continue
            items.append(deepcopy(item))
        result[cat] = items
    return result


def estimate_building_dead_weight_kn(building: Any, roof_id: str, structure_id: str = "rcc_m25_frame") -> float:
    """Estimate indicative gravity dead weight (kN) for overturning restoring moment checks."""
    roof_mat = get_material("roof_panels", roof_id)
    struct_mat = get_material("structural_systems", structure_id)
    plan_area = float(building.width * building.depth)
    taper_factor = 1.0 - float(building.taper_ratio) + (float(building.taper_ratio) ** 2) / 3.0
    effective_plan_area = plan_area * taper_factor
    story_h = float(struct_mat.get("typical_story_height_m", 3.5))
    num_floors = max(1.0, float(building.height) / story_h)
    floor_dead_kpa = float(struct_mat.get("dead_load_per_floor_kpa", 7.5))
    roof_dead_kpa = float(roof_mat.get("dead_load_kpa") or 0.2)
    return float(effective_plan_area * (num_floors * floor_dead_kpa + roof_dead_kpa))


def estimate_envelope_cost_index(building: Any, glass_id: str, roof_id: str, structure_id: str = "rcc_m25_frame") -> float:
    """Indicative relative envelope + structure cost index (USD) for baseline vs modified comparison."""
    glass_mat = get_material("glass_facades", glass_id)
    roof_mat = get_material("roof_panels", roof_id)
    struct_mat = get_material("structural_systems", structure_id)
    perimeter = 2.0 * (building.width + building.depth) * (1.0 - 0.5 * building.taper_ratio)
    wall_area = perimeter * building.height
    glazing_area = 0.45 * wall_area
    roof_area = building.width * building.depth * ((1.0 - building.taper_ratio) ** 2) / max(0.5, float(abs(__import__("math").cos(__import__("math").radians(building.roof_pitch)))))
    floor_count = max(1.0, building.height / float(struct_mat.get("typical_story_height_m", 3.5)))
    gross_floor_area = building.width * building.depth * floor_count
    cost = (
        glazing_area * float(glass_mat.get("cost_index_usd_m2", 100.0))
        + roof_area * float(roof_mat.get("cost_index_usd_m2", 60.0))
        + gross_floor_area * float(struct_mat.get("cost_index_usd_m2", 280.0))
    )
    return round(float(cost), 2)
