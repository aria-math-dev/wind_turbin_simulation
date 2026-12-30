"""Automated API tests for v1 endpoints: meta, materials DB, history, 360 sweep, comparisons, reports."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.materials import MATERIALS_DB
from backend.storage import SIMULATION_STORE

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state():
    SIMULATION_STORE.clear()
    MATERIALS_DB.reset()
    yield
    SIMULATION_STORE.clear()
    MATERIALS_DB.reset()


def test_meta_and_openapi_contract():
    r = client.get("/api/v1/meta")
    assert r.status_code == 200
    body = r.json()
    assert body["api_version"] == "2.0.0"
    assert "POST /api/v1/compare" in body["endpoints"]
    schema = app.openapi()
    for path in ("/simulate", "/api/v1/simulate", "/api/v1/wind/sweep",
                 "/api/v1/simulations", "/api/v1/materials", "/api/v1/compare", "/api/v1/reports"):
        assert path in schema["paths"]


def test_materials_database_crud_and_usage():
    r = client.get("/api/v1/materials")
    assert r.status_code == 200
    data = r.json()
    assert "annealed_6mm" in data["glass_facades"]
    assert "rcc_circular_pile" in data["structural_systems"]

    r_cat = client.get("/api/v1/materials?category=roof_panels")
    assert r_cat.status_code == 200
    assert "standing_seam_cyclone_clips" in r_cat.json()["materials"]

    r_one = client.get("/api/v1/materials/glass_facades/cyclone_laminated_igu_12mm_plus")
    assert r_one.status_code == 200
    assert r_one.json()["ultimate_kpa"] == 6.0

    assert client.get("/api/v1/materials/glass_facades/nonexistent").status_code == 404

    # Register custom hurricane glazing and immediately run a simulation with it
    custom = {
        "category": "glass_facades",
        "material_id": "custom_triple_hurricane_glass",
        "name": "Custom Triple Laminated Hurricane Glass (18 mm)",
        "onset_kpa": 5.5,
        "ultimate_kpa": 8.2,
        "triggers_internal_breach": False,
        "cost_per_m2_usd": 520.0,
    }
    r_post = client.post("/api/v1/materials", json=custom)
    assert r_post.status_code == 201
    assert r_post.json()["custom"] is True

    sim = client.post("/api/v1/simulate", json={
        "building": {},
        "wind": {"speed_m_s": 50, "terrain": "coastal", "angle_deg": 30},
        "materials": {"glass": "custom_triple_hurricane_glass", "roof": "rcc_slab_cast_in_situ"},
    })
    assert sim.status_code == 200
    assert sim.json()["wind"]["breached"] is False


def test_simulation_history_filtering_and_deletion():
    r1 = client.post("/api/v1/simulate", json={
        "label": "Coastal Baseline",
        "building": {},
        "wind": {"speed_m_s": 50, "terrain": "coastal", "angle_deg": 0},
        "surge": {"depth_m": 2, "shear_capacity_kn": 500, "moment_capacity_kn_m": 2500},
    })
    assert r1.status_code == 200
    id1 = r1.json()["simulation_id"]

    r2 = client.post("/api/v1/simulate", json={
        "label": "Urban Protected",
        "building": {"corner_chamfer": 2, "roof_pitch": 30, "roof_type": "hip", "dead_load_kpa": 8.0},
        "wind": {"speed_m_s": 25, "terrain": "urban", "angle_deg": 45},
        "materials": {"glass": "cyclone_laminated_igu_12mm_plus", "roof": "rcc_slab_cast_in_situ"},
    })
    assert r2.status_code == 200
    id2 = r2.json()["simulation_id"]
    assert r2.json()["risk"]["structural_summary"]["overturning_safety_factor"] > 1.0

    listed = client.get("/api/v1/simulations").json()
    assert listed["total"] == 2
    assert len(listed["items"]) == 2

    urban_only = client.get("/api/v1/simulations?terrain=urban&min_score=50").json()
    assert urban_only["total"] == 1
    assert urban_only["items"][0]["simulation_id"] == id2

    fetched = client.get(f"/api/v1/simulations/{id1}")
    assert fetched.status_code == 200
    assert fetched.json()["label"] == "Coastal Baseline"
    assert fetched.json()["result"]["risk"]["moment_assessed"] is True

    deleted = client.delete(f"/api/v1/simulations/{id1}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/api/v1/simulations/{id1}").status_code == 404


def test_wind_sweep_and_design_comparison_apis():
    sweep = client.post("/api/v1/wind/sweep", json={
        "building": {"width": 24, "depth": 14, "height": 12},
        "wind": {"speed_m_s": 44, "terrain": "coastal"},
        "step_deg": 45,
    })
    assert sweep.status_code == 200
    sw = sweep.json()
    assert sw["count"] == 8
    assert sw["max_overturning_moment_kn_m"] > 0

    comp = client.post("/api/v1/compare", json={
        "wind": {"speed_m_s": 48, "terrain": "coastal", "angle_deg": 0},
        "surge": {"depth_m": 2.5, "shear_capacity_kn": 600, "moment_capacity_kn_m": 4000},
        "include_360_sweep": True,
        "sweep_step_deg": 90,
        "candidates": [
            {
                "name": "Baseline Box",
                "building": {"width": 20, "depth": 16, "height": 12},
                "materials": {"glass": "annealed_6mm", "roof": "corrugated_metal_standard_screws"},
            },
            {
                "name": "Cyclone Hardened",
                "building": {
                    "width": 20, "depth": 16, "height": 12,
                    "corner_chamfer": 2, "taper_ratio": 0.25,
                    "roof_pitch": 30, "roof_type": "hip",
                    "stilt_height": 3, "stilt_shape": "circular",
                },
                "materials": {"glass": "cyclone_laminated_igu_12mm_plus", "roof": "rcc_slab_cast_in_situ"},
            },
        ],
    })
    assert comp.status_code == 200
    c = comp.json()
    assert c["recommended"] == "Cyclone Hardened"
    assert c["rankings"][0]["rank"] == 1
    assert c["rankings"][0]["deltas_vs_baseline"]["peak_suction_pct"] < 0
    assert c["rankings"][0]["deltas_vs_baseline"]["combined_base_shear_pct"] < 0
    assert c["rankings"][0]["sweep_max_suction_kpa"] > 0

    # Also test comparing saved simulation_ids
    s1 = client.post("/api/v1/simulate", json={"label": "Run A", "building": {}}).json()["simulation_id"]
    s2 = client.post("/api/v1/simulate", json={
        "label": "Run B",
        "building": {"corner_chamfer": 2, "roof_pitch": 30, "roof_type": "hip"},
        "materials": {"glass": "cyclone_laminated_igu_12mm_plus", "roof": "rcc_slab_cast_in_situ"},
    }).json()["simulation_id"]
    comp_saved = client.post("/api/v1/compare", json={"simulation_ids": [s1, s2]})
    assert comp_saved.status_code == 200
    assert comp_saved.json()["recommended"] == "Run B"


def test_report_apis_json_markdown_csv():
    sim = client.post("/api/v1/simulate", json={
        "label": "Mumbai Coastal Tower",
        "building": {"width": 20, "depth": 16, "height": 18, "stilt_height": 3, "stilt_shape": "circular"},
        "wind": {"speed_m_s": 44, "terrain": "coastal", "angle_deg": 45},
        "surge": {"depth_m": 2.0, "shear_capacity_kn": 500, "moment_capacity_kn_m": 6000},
    }).json()
    sim_id = sim["simulation_id"]

    r_json = client.get(f"/api/v1/reports/{sim_id}?format=json")
    assert r_json.status_code == 200
    rj = r_json.json()
    assert rj["simulation_id"] == sim_id
    assert rj["wind_assessment"]["angle_deg"] == 45.0
    assert rj["structural_combined"]["combined_overturning_moment_kn_m"] > 0

    r_md = client.get(f"/api/v1/reports/{sim_id}?format=markdown")
    assert r_md.status_code == 200
    assert "# MDP Structural Wind & Coastal Surge Report" in r_md.text
    assert "Mumbai Coastal Tower" in r_md.text

    r_csv = client.get(f"/api/v1/reports/{sim_id}?format=csv")
    assert r_csv.status_code == 200
    rows = list(csv.reader(io.StringIO(r_csv.text)))
    assert rows[0] == ["section", "name", "metric", "value", "unit"]
    assert len(rows) > 10

    # Inline report generation without saving
    r_inline = client.post("/api/v1/reports", json={
        "format": "markdown",
        "simulation": {"building": {}, "wind": {"speed_m_s": 35, "angle_deg": 90}},
    })
    assert r_inline.status_code == 200
    assert "Azimuth 90.0 deg" in r_inline.text
