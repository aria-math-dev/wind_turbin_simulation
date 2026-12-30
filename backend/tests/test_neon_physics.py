"""Unit tests for 360-degree wind physics, overturning moments, numerical solvers, and V&V benchmarks."""

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.benchmarks import run_benchmarks
from backend.geometry import Building, generate_mesh
from backend.main import app
from backend.risk_engine import Materials, evaluate
from backend.surge_solver import Surge, solve_surge
from backend.wind_solver import Wind, solve_wind, surface_pressures

client = TestClient(app)


def test_360_degree_wind_flow_alignment_and_wake_rotation():
    b = Building(width=20, depth=20, height=12)
    mesh = generate_mesh(b)

    for angle in (0.0, 90.0, 180.0, 270.0, 45.0):
        res = solve_wind(mesh, b, Wind(speed_m_s=40.0, direction_deg=angle), "annealed_6mm")
        assert res["direction_deg"] == pytest.approx(angle % 360.0)
        vecs = np.array(res["vectors"])
        ux, uy = vecs[:, 3], vecs[:, 4]
        rad = math.radians(angle)
        mean_along = float(np.mean(ux * math.cos(rad) + uy * math.sin(rad)))
        mean_cross = float(np.mean(-ux * math.sin(rad) + uy * math.cos(rad)))
        assert mean_along > 25.0
        assert abs(mean_cross) < 2.0
        assert res["solver"]["converged"]
        assert res["solver"]["relative_residual"] <= 1e-4

    # 360 degrees wraps identically to 0 degrees.
    r0 = surface_pressures(mesh, b, Wind(speed_m_s=44.0, direction_deg=0.0), "annealed_6mm")
    r360 = surface_pressures(mesh, b, Wind(speed_m_s=44.0, direction_deg=360.0), "annealed_6mm")
    assert r0["overturning"]["total_overturning_moment_kn_m"] == pytest.approx(
        r360["overturning"]["total_overturning_moment_kn_m"], rel=1e-6
    )


def test_360_degree_rectangular_aspect_ratio_and_rotational_symmetry():
    # Rectangular building (width=30 along y, depth=10 along x):
    # At 0 deg wind hits the wide 30m face -> larger overturning moment than at 90 deg (10m face).
    rect = Building(width=30, depth=10, height=12)
    mesh = generate_mesh(rect)
    r0 = surface_pressures(mesh, rect, Wind(speed_m_s=40.0, direction_deg=0.0), "cyclone_laminated_igu_12mm_plus")
    r90 = surface_pressures(mesh, rect, Wind(speed_m_s=40.0, direction_deg=90.0), "cyclone_laminated_igu_12mm_plus")
    assert r0["overturning"]["effective_breadth_m"] == pytest.approx(30.0)
    assert r90["overturning"]["effective_breadth_m"] == pytest.approx(10.0)
    assert r0["overturning"]["total_overturning_moment_kn_m"] > r90["overturning"]["total_overturning_moment_kn_m"]

    # Opposite wind directions (0 vs 180) produce opposite sign base shear but equal overturning magnitude.
    r180 = surface_pressures(mesh, rect, Wind(speed_m_s=40.0, direction_deg=180.0), "cyclone_laminated_igu_12mm_plus")
    assert r0["overturning"]["base_shear_x_kn"] == pytest.approx(-r180["overturning"]["base_shear_x_kn"], rel=1e-4)
    assert r0["overturning"]["total_overturning_moment_kn_m"] == pytest.approx(
        r180["overturning"]["total_overturning_moment_kn_m"], rel=1e-4
    )


def test_wind_and_surge_overturning_moments_and_vector_combination():
    b = Building(width=20, depth=16, height=12, stilt_height=0)
    mesh = generate_mesh(b)

    # Surge analytical hydrostatic moment check: M_hs = (1/6) * rho_w * g * d^3 * B
    surge_0 = solve_surge(mesh, b, Surge(depth_m=3.0, froude=0.7, direction_deg=0.0))
    gamma_w = 1025.0 * 9.81 / 1000.0
    expected_m_hs = (1.0 / 6.0) * gamma_w * (3.0**3) * 20.0
    assert surge_0["overturning"]["hydrostatic_moment_kn_m"] == pytest.approx(expected_m_hs, rel=1e-4)
    assert surge_0["overturning"]["hydrodynamic_moment_kn_m"] > 0
    assert surge_0["wave_and_debris"]["breaking_wave_force_kn"] > 0
    assert surge_0["wave_and_debris"]["debris_impact_force_kn"] > 0

    # Circular stilts reduce stilt hydrodynamic drag compared to square stilts.
    b_stilt = Building(width=20, depth=16, height=12, stilt_height=4.0)
    m_stilt = generate_mesh(b_stilt)
    sq_res = solve_surge(m_stilt, b_stilt, Surge(depth_m=3.0, stilt_shape="square"))
    circ_res = solve_surge(m_stilt, b_stilt, Surge(depth_m=3.0, stilt_shape="circular"))
    assert circ_res["overturning"]["stilt_drag_kn"] < sq_res["overturning"]["stilt_drag_kn"]

    # Aligned wind (0 deg) + surge (0 deg) yields larger combined moment than opposing (180 deg) surge.
    wind_0 = solve_wind(mesh, b, Wind(speed_m_s=44.0, direction_deg=0.0), "annealed_6mm")
    surge_180 = solve_surge(mesh, b, Surge(depth_m=3.0, froude=0.7, direction_deg=180.0))
    risk_aligned = evaluate(wind_0, surge_0, Materials(), capacity=None, building=b)
    risk_opposed = evaluate(wind_0, surge_180, Materials(), capacity=None, building=b)
    assert risk_aligned["overturning"]["combined_moment_kn_m"] > risk_opposed["overturning"]["combined_moment_kn_m"]
    assert risk_aligned["overturning"]["factor_of_safety"] is not None

    # Explicit overturning capacity failure triggers critical zone.
    risk_fail = evaluate(
        wind_0, surge_0, Materials(), capacity=None, building=b, overturning_capacity_kn_m=100.0
    )
    assert risk_fail["overturning_assessed"]
    assert any(z["zone"] == "overturning" and z["severity"] == "ultimate" for z in risk_fail["critical_zones"])


def test_numerical_solver_diagnostics_and_quiescent_shallow_water():
    b = Building(width=20, depth=16, height=12)
    mesh = generate_mesh(b)

    w = solve_wind(mesh, b, Wind(speed_m_s=44.0, direction_deg=30.0), "annealed_6mm")
    assert w["solver"]["method"] == "jacobi_pcg"
    assert w["solver"]["converged"] is True
    assert w["solver"]["mass_flux_balance_error"] < 0.05

    s = solve_surge(mesh, b, Surge(depth_m=2.5, froude=0.7))
    assert s["solver"]["method"] == "hll_ssp_rk2"
    assert s["solver"]["steps"] == 48
    assert s["solver"]["min_dt_s"] > 0


def test_engineering_benchmarks_pass_and_api_endpoint():
    report = run_benchmarks(include_flow_checks=True)
    assert report["total_benchmarks"] == 10
    assert report["all_passed"], f"Failed benchmarks: {[b for b in report['benchmarks'] if not b['passed']]}"

    resp = client.get("/benchmarks?include_flow=false")
    assert resp.status_code == 200
    data = resp.json()
    assert data["all_passed"] is True
    assert data["total_benchmarks"] == 8
