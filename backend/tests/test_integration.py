"""Acceptance cases from the independent December review, plus public API boundaries."""
from base64 import b64encode

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import demo, main
from backend.geometry import Building, generate_mesh
from backend.limits import MAX_BODY
from backend.surge_solver import Surge, solve_surge
from backend.wind_solver import Wind, integrate_faces, surface_pressures

GLASS = "annealed_6mm"


@pytest.mark.parametrize("speed,reference", [(100, .463), (150, 1.042), (200, 1.852),
                                              (250, 2.894), (280, 3.630), (300, 4.167)])
def test_pressure_reference(speed, reference):
    # Open terrain at 10 m. Remove the configured design and corner coefficients.
    b = Building(height=10, roof_type="flat")
    result = surface_pressures(generate_mesh(b), b, Wind(speed_m_s=speed / 3.6, terrain="open"), GLASS)
    corner = next(s for s in result["surfaces"] if s["zone"] == "roof_corner")
    cpi = .7 if result["breached"] else .2
    q = abs(corner["pressure_kpa"]) / (.9 * (2.8 + cpi))
    assert q == pytest.approx(reference, rel=.005)


def test_uniform_wall_resultant_and_rotational_wrap():
    b = Building(width=20, height=12, depth=16)
    mesh = generate_mesh(b)
    pressure = np.where(mesh.face_normals[:, 0] < -.99, 2.0, 0.0)
    force, moment = integrate_faces(mesh, pressure)
    # 2 kPa over 240 m² with the resultant acting at 6 m above grade.
    np.testing.assert_allclose(force, [480, 0, 0], rtol=.01, atol=1e-8)
    np.testing.assert_allclose(moment, [0, 2880, 0], rtol=.01, atol=1e-8)
    a, b360 = [surface_pressures(mesh, b, Wind(angle_deg=a), GLASS) for a in (0, 360)]
    assert a == b360


def test_breach_changes_local_peaks_only():
    b = Building(height=10)
    mesh = generate_mesh(b)
    wind = Wind(terrain="open", speed_m_s=75)
    weak, strong = [surface_pressures(mesh, b, wind, g)
                    for g in (GLASS, "cyclone_laminated_igu_12mm_plus")]
    assert weak["breached"] and not strong["breached"]
    assert weak["peak_suction_kpa"] > strong["peak_suction_kpa"]
    for key in ("force_vector_kn", "moment_vector_kn_m"):
        assert weak[key] == strong[key]


@pytest.mark.parametrize("angle", [0, 35, 90, 225])
def test_boundary_balance_and_surge_reference(angle):
    b = Building(width=20, height=12, depth=16)
    result = solve_surge(generate_mesh(b), b, Surge(depth_m=2, froude=.7, angle_deg=angle))
    grid = result["grid"]
    depth = np.asarray(grid["depth_m"])
    assert np.isfinite(depth).all() and depth.min() >= 0
    d = grid["solver_diagnostics"]
    assert d["stable"] and d["steps"] == 40
    assert d["mass_balance_error"] < .01
    if angle == 0:
        assert result["hydrostatic_kn"] == pytest.approx(402.21, rel=.005)
        assert result["hydrodynamic_base_shear_kn"] == pytest.approx(394.17, rel=.005)
        assert result["base_shear_kn"] == pytest.approx(796.38, rel=.005)
        assert result["overturning_moment_kn_m"] == pytest.approx(662.31, rel=.01)


def test_upload_report_provenance_and_no_irrecoverable_history():
    mesh = generate_mesh(Building()).export(file_type="stl")
    body = {"mesh": {"format": "stl", "data_base64": b64encode(mesh).decode()}}
    with TestClient(main.app) as client:
        report = client.post("/api/v1/reports", json={"simulation": body}).json()
        assert report["design_basis"]["mesh_uploaded"]
        assert "data_base64" not in str(report)
        assert client.post("/api/v1/simulate", json={**body, "save_history": True}).status_code == 422


def test_zero_demand_has_no_invented_stability_factor():
    with TestClient(main.app) as client:
        body = {"building": {"dead_load_kpa": 8}, "wind": {"speed_m_s": 0}}
        risk = client.post("/simulate", json=body).json()["risk"]
        assert risk["structural_summary"]["overturning_safety_factor"] is None
        assert any("undefined" in note for note in risk["warnings"])


def test_public_boundaries():
    with TestClient(main.app) as private_client:
        private_meta = private_client.get("/api/v1/meta").json()
        assert private_meta["history_enabled"] is True
        assert private_meta["max_compare_candidates"] == 10
    with TestClient(demo.app) as client:
        meta = client.get("/api/v1/meta").json()
        assert meta["history_enabled"] is False
        assert meta["max_compare_candidates"] == 4
        assert not any("simulations" in route for route in meta["endpoints"])
        assert client.get("/api/v1/materials").status_code == 200
        assert client.post("/api/v1/materials", json={}).status_code == 405
        assert client.get("/api/v1/simulations").status_code == 404
        assert client.get("/api/v1/reports/private").status_code == 404
        body = {"building": {}, "save_history": True}
        for path in ("/simulate", "/api/v1/simulate"):
            assert client.post(path, json=body).status_code == 422
        assert client.post("/api/v1/reports", json={"simulation": body}).status_code == 422
        assert client.post("/api/v1/compare", json={"simulation_ids": ["a", "b"]}).status_code == 422
        five = {"candidates": [{"name": f"v{i}"} for i in range(5)]}
        assert client.post("/api/v1/compare", json=five).status_code == 422
        assert client.post("/api/v1/wind/sweep", json={"building": {}, "step_deg": 5}).status_code == 422
        for payload in (b"x" * (MAX_BODY + 1), iter([b"x" * MAX_BODY, b"x"])):
            assert client.post("/simulate", content=payload).status_code == 413


def test_public_workflow():
    with TestClient(demo.app) as client:
        body = {"building": {}, "wind": {"angle_deg": 30}, "surge": {"depth_m": 2, "angle_deg": 90}}
        result = client.post("/api/v1/simulate", json=body).json()
        assert "simulation_id" not in result
        assert result["surge"]["angle_deg"] == 90 and result["wind"]["angle_deg"] == 30
        assert client.post("/api/v1/reports", json={"simulation": body, "format": "csv"}).text.startswith("section,")
        assert client.post("/api/v1/wind/sweep", json={"building": {}}).status_code == 200
        pair = {"candidates": [{"name": "base"}, {"name": "modified", "building": {"width": 12}}]}
        assert client.post("/api/v1/compare", json=pair).status_code == 200


def test_deadline_releases_capacity(monkeypatch):
    with TestClient(demo.app) as client:
        monkeypatch.setattr(demo, "DEADLINE_SECONDS", 0)
        assert client.post("/simulate", json={"building": {}}).status_code == 504
        assert demo.SLOTS.borrowed_tokens == 0
