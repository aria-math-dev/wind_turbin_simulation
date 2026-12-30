from base64 import b64encode

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.geometry import Building, generate_mesh
from backend.main import app
from backend.surge_solver import Surge, solve_surge

client = TestClient(app)


def test_health_and_cors():
    assert client.get("/health").json() == {"status": "ok"}
    for origin, allowed in [("http://localhost:3000", True), ("https://example.com", False)]:
        r = client.options("/simulate", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
        assert (r.headers.get("access-control-allow-origin") == origin) is allowed


@pytest.mark.parametrize("body", [
    {}, {"building": {"width": 5, "corner_chamfer": 3}},
    {"building": {}, "wind": {"speed_m_s": -1}},
    {"building": {}, "surge": {"shear_capacity_kn": 0}},
    {"mesh": {"format": "obj", "data_base64": "bm90IGFuIG9iag=="}},
    {"mesh": {"format": "stl", "data_base64": "!!!"}},
    {"building": {}, "mesh": {"format": "stl", "data_base64": "abc"}},
])
def test_invalid_requests(body):
    assert client.post("/simulate", json=body).status_code == 422


def test_surge_runup_and_drag():
    b = Building()
    result = solve_surge(generate_mesh(b), b, Surge(depth_m=2))
    depths = np.array(result["grid"]["depth_m"])
    assert depths.shape == (40, 30)
    assert np.isfinite(depths).all() and depths.min() == 0
    assert depths[12, 15] > 2 > depths[23, 15]
    assert result["hydrodynamic_base_shear_kn"] == pytest.approx(1.025 * 40 * 0.7**2 * 9.81 * 2)
    assert result["hydrostatic_kn"] == pytest.approx(0.5 * 1.025 * 9.81 * 4 * 20)
    raised = Building(stilt_height=3)
    elevated = solve_surge(generate_mesh(raised), raised, Surge(depth_m=2))
    assert elevated["hydrostatic_kn"] == 0
    assert 0 < elevated["base_shear_kn"] < result["base_shear_kn"]


def test_score_and_base_failure():
    body = {"building": {}, "wind": {"speed_m_s": 0}}
    response = client.post("/simulate", json=body)
    assert response.status_code == 200
    assert response.json()["risk"]["resilience_score"] == 100
    assert response.json()["surge"]["grid"]["max_depth_m"] == 0
    body["surge"] = {"depth_m": 2}
    risk = client.post("/simulate", json=body).json()["risk"]
    assert not risk["surge_assessed"] and risk["warnings"]
    body["surge"]["shear_capacity_kn"] = 2 * (1.025 * 40 * 0.7**2 * 9.81 * 2 + 0.5 * 1.025 * 9.81 * 4 * 20)
    assert client.post("/simulate", json=body).json()["risk"]["resilience_score"] == 50
    body["surge"]["shear_capacity_kn"] = 100
    risk = client.post("/simulate", json=body).json()["risk"]
    assert risk["surge_assessed"] and risk["resilience_score"] == 0
    assert risk["critical_zones"][0]["zone"] == "base"


def test_uploaded_mesh_and_roof_failure():
    data = generate_mesh(Building()).export(file_type="stl")
    r = client.post("/simulate", json={"mesh": {"format": "stl", "data_base64": b64encode(data).decode()}})
    assert r.status_code == 200
    assert any(z["zone"] == "roof_corner" and z["severity"] == "ultimate"
               for z in r.json()["risk"]["critical_zones"])


def test_surge_tiny_and_extreme_depth_stability():
    b = Building()
    tiny = solve_surge(generate_mesh(b), b, Surge(depth_m=1e-10))
    assert np.isfinite(tiny["grid"]["depth_m"]).all()
    assert tiny["grid"]["elapsed_s"] == 0.0
    wide = Building(width=500, depth=1)
    extreme = solve_surge(generate_mesh(wide), wide, Surge(depth_m=30, froude=1.5))
    assert np.isfinite(extreme["grid"]["depth_m"]).all()
    assert extreme["grid"]["max_depth_m"] > 0

