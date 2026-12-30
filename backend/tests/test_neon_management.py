"""Unit tests for material database, simulation history, saved scenarios, comparisons, and reports."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.materials_db import reset_custom_materials
from backend.storage import init_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_simulator.db"
    monkeypatch.setenv("SIMULATOR_DB_PATH", str(db_file))
    reset_custom_materials()
    init_db()
    yield
    reset_custom_materials()


def test_material_database_list_filter_and_custom_registration():
    res = client.get("/materials")
    assert res.status_code == 200
    data = res.json()
    assert set(data.keys()) == {"glass_facades", "roof_panels", "structural_systems"}
    assert len(data["glass_facades"]) >= 3
    assert len(data["roof_panels"]) >= 5
    assert len(data["structural_systems"]) >= 5

    # Filter coastal-rated glass with ultimate >= 4.0 kPa
    filtered = client.get("/materials?category=glass_facades&coastal_rated=true&min_ultimate_kpa=4.0")
    assert filtered.status_code == 200
    items = filtered.json()["glass_facades"]
    assert len(items) >= 1
    assert all(m["coastal_rated"] and m["ultimate_kpa"] >= 4.0 for m in items)

    # Register a custom glazing material and use it in /simulate
    custom = {
        "id": "hurricane_triple_glazed_24mm",
        "category": "glass_facades",
        "name": "Hurricane Triple-Glazed Impact Unit (24 mm)",
        "onset_kpa": 5.5,
        "ultimate_kpa": 8.0,
        "coastal_rated": True,
        "cost_index_usd_m2": 320.0,
    }
    created = client.post("/materials", json=custom)
    assert created.status_code == 201
    assert created.json()["is_builtin"] is False

    detail = client.get("/materials/glass_facades/hurricane_triple_glazed_24mm")
    assert detail.status_code == 200
    assert detail.json()["ultimate_kpa"] == 8.0

    sim = client.post(
        "/simulate",
        json={
            "building": {"width": 20, "depth": 16, "height": 12},
            "wind": {"speed_m_s": 50, "terrain": "coastal", "direction_deg": 45},
            "materials": {
                "glass": "hurricane_triple_glazed_24mm",
                "roof": "rcc_slab_cast_in_situ",
                "structure": "rcc_m40_coastal_grade",
            },
        },
    )
    assert sim.status_code == 200
    assert sim.json()["risk"]["material_summary"]["glass"]["id"] == "hurricane_triple_glazed_24mm"

    # Overwriting built-in material fails with 422
    dup = client.post("/materials", json={**custom, "id": "annealed_6mm"})
    assert dup.status_code == 422


def test_simulation_history_and_saved_scenarios_lifecycle():
    # Built-in scenarios are pre-seeded
    sc_list = client.get("/scenarios")
    assert sc_list.status_code == 200
    assert len(sc_list.json()["items"]) >= 4

    # Save via /simulate?save=true
    sim_resp = client.post(
        "/simulate?save=true&name=QuickRun&is_baseline=true",
        json={"building": {}, "wind": {"speed_m_s": 40, "direction_deg": 90}},
    )
    assert sim_resp.status_code == 200
    run_id = sim_resp.json()["run_id"]
    assert run_id.startswith("sim-")

    # Save via POST /history
    hist_create = client.post(
        "/history",
        json={
            "name": "Mitigated Coastal Variant",
            "tags": ["coastal", "mitigated"],
            "simulation": {
                "building": {"corner_chamfer": 2, "taper_ratio": 0.25, "roof_pitch": 30, "stilt_height": 3},
                "wind": {"speed_m_s": 40, "direction_deg": 90},
                "surge": {"depth_m": 2.0, "shear_capacity_kn": 500},
                "materials": {
                    "glass": "cyclone_laminated_igu_12mm_plus",
                    "roof": "standing_seam_cyclone_clips",
                },
            },
        },
    )
    assert hist_create.status_code == 201
    run_id_2 = hist_create.json()["id"]

    # List & filter history
    hist_list = client.get("/history?tag=mitigated")
    assert hist_list.status_code == 200
    assert hist_list.json()["total"] == 1
    assert hist_list.json()["items"][0]["id"] == run_id_2

    # Get & delete history item
    assert client.get(f"/history/{run_id}").status_code == 200
    assert client.delete(f"/history/{run_id}").json()["deleted"] is True
    assert client.get(f"/history/{run_id}").status_code == 404

    # Create, update, run, and delete a custom scenario
    sc_create = client.post(
        "/scenarios",
        json={
            "name": "Custom Arabian Sea Test",
            "description": "Custom test scenario",
            "category": "custom",
            "request": {"building": {"width": 18, "depth": 14, "height": 10}, "wind": {"speed_m_s": 45}},
        },
    )
    assert sc_create.status_code == 201
    sc_id = sc_create.json()["id"]

    sc_upd = client.put(f"/scenarios/{sc_id}", json={"description": "Updated description"})
    assert sc_upd.status_code == 200
    assert sc_upd.json()["description"] == "Updated description"

    sc_run = client.post(f"/scenarios/{sc_id}/run?save=true")
    assert sc_run.status_code == 200
    assert "run_id" in sc_run.json()
    assert "wind" in sc_run.json()["result"]

    assert client.delete(f"/scenarios/{sc_id}").json()["deleted"] is True
    # Deleting built-in scenario is blocked
    assert client.delete("/scenarios/scenario-mumbai-cyclone-baseline").status_code == 400


def test_baseline_vs_modified_design_comparison():
    resp = client.post(
        "/compare",
        json={
            "baseline": {
                "label": "Unmitigated Baseline",
                "scenario_id": "scenario-mumbai-cyclone-baseline",
            },
            "variants": [
                {
                    "label": "Aerodynamic + Stilts Mitigated",
                    "simulation": {
                        "building": {
                            "width": 20, "depth": 16, "height": 12,
                            "corner_chamfer": 2, "taper_ratio": 0.25, "roof_pitch": 30, "stilt_height": 3,
                        },
                        "wind": {"speed_m_s": 44, "terrain": "coastal", "direction_deg": 0},
                        "surge": {"depth_m": 2.0, "froude": 0.7, "shear_capacity_kn": 600, "stilt_shape": "circular"},
                        "materials": {
                            "glass": "cyclone_laminated_igu_12mm_plus",
                            "roof": "standing_seam_cyclone_clips",
                            "structure": "rcc_m40_coastal_grade",
                        },
                    },
                }
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["recommended_design"] == "Aerodynamic + Stilts Mitigated"
    comp = data["comparisons"][0]
    assert comp["verdict"] == "improved"
    assert comp["deltas"]["resilience_score"]["absolute"] > 0
    assert comp["deltas"]["peak_roof_suction_kpa"]["absolute"] < 0
    assert comp["deltas"]["surge_base_shear_kn"]["absolute"] < 0
    assert len(comp["improvements"]) >= 2


def test_report_data_management_and_exports():
    # Create a report from an inline simulation
    rep_resp = client.post(
        "/reports",
        json={
            "title": "Coastal Tower Wind & Surge Screening",
            "project_name": "MDP Coastal Resilience",
            "author": "Neon Backend Team",
            "notes": "Initial baseline evaluation at 45 deg wind.",
            "tags": ["baseline", "coastal"],
            "simulation": {
                "building": {"width": 20, "depth": 16, "height": 12, "corner_chamfer": 2},
                "wind": {"speed_m_s": 44, "terrain": "coastal", "direction_deg": 45},
                "surge": {"depth_m": 2.0, "shear_capacity_kn": 500},
            },
        },
    )
    assert rep_resp.status_code == 201
    rep = rep_resp.json()
    rep_id = rep["id"]
    assert rep["status"] == "draft"
    assert rep["data"]["executive_summary"]["resilience_score"] >= 0

    # List & patch report
    listed = client.get("/reports?tag=coastal")
    assert listed.status_code == 200
    assert any(r["id"] == rep_id for r in listed.json()["items"])

    patched = client.patch(f"/reports/{rep_id}", json={"status": "final", "notes": "Reviewed and approved."})
    assert patched.status_code == 200
    assert patched.json()["status"] == "final"

    # Export in JSON, Markdown, and CSV formats
    exp_json = client.get(f"/reports/{rep_id}/export?format=json")
    assert exp_json.status_code == 200
    assert exp_json.json()["id"] == rep_id

    exp_md = client.get(f"/reports/{rep_id}/export?format=markdown")
    assert exp_md.status_code == 200
    assert "# Coastal Tower Wind & Surge Screening" in exp_md.text
    assert "| Zone | External Cp |" in exp_md.text

    exp_csv = client.get(f"/reports/{rep_id}/export?format=csv")
    assert exp_csv.status_code == 200
    assert "zone,cp,pressure_kpa,x_m,y_m,z_m" in exp_csv.text

    # Delete report
    assert client.delete(f"/reports/{rep_id}").json()["deleted"] is True
    assert client.get(f"/reports/{rep_id}").status_code == 404
