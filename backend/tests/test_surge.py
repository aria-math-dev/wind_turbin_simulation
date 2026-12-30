"""Automated physics, overturning moment, and SSP-RK2 numerical stability tests for storm surge."""

import numpy as np
import pytest

from backend.geometry import Building, generate_mesh
from backend.surge_solver import G, RHO, Surge, solve_surge


def test_surge_analytical_forces_and_overturning_moment():
    b = Building(width=20, depth=16, height=12)
    depth = 2.0
    froude = 0.7
    res = solve_surge(generate_mesh(b), b, Surge(depth_m=depth, froude=froude))

    speed = froude * np.sqrt(G * depth)
    expected_drag = 0.5 * RHO * speed**2 * (20.0 * depth * 2.0) / 1000.0
    expected_static = 0.5 * RHO * G * 20.0 * depth**2 / 1000.0
    expected_moment = expected_drag * (depth / 2.0) + expected_static * (depth / 3.0)

    assert res["hydrodynamic_base_shear_kn"] == pytest.approx(expected_drag, rel=1e-4)
    assert res["hydrostatic_kn"] == pytest.approx(expected_static, rel=1e-4)
    assert res["base_shear_kn"] == pytest.approx(expected_drag + expected_static, rel=1e-4)
    assert res["overturning_moment_kn_m"] == pytest.approx(expected_moment, rel=1e-4)
    assert res["buoyancy_kn"] == pytest.approx(RHO * G * 20.0 * 16.0 * depth / 1000.0, rel=1e-3)
    assert res["breaking_wave_kn"] > 0
    assert res["debris_impact_kn"] > 0
    assert res["grid"]["solver_diagnostics"]["method"] == "ssp_rk2_rusanov_kp"
    assert res["grid"]["solver_diagnostics"]["stable"] is True


def test_circular_vs_square_stilts_and_unmitigated_leg_drag():
    sq = Building(width=20, depth=16, height=12, stilt_height=3, stilt_shape="square", corner_chamfer=0)
    sq_chamfer = Building(width=20, depth=16, height=12, stilt_height=3, stilt_shape="square", corner_chamfer=2)
    circ = Building(width=20, depth=16, height=12, stilt_height=3, stilt_shape="circular", corner_chamfer=0)

    r_sq = solve_surge(generate_mesh(sq), sq, Surge(depth_m=2.0))
    r_sq_ch = solve_surge(generate_mesh(sq_chamfer), sq_chamfer, Surge(depth_m=2.0))
    r_circ = solve_surge(generate_mesh(circ), circ, Surge(depth_m=2.0))

    assert r_sq["hydrostatic_kn"] == 0.0
    assert r_circ["hydrostatic_kn"] == 0.0
    # Superstructure chamfer must NOT falsely reduce unchamfered square stilt drag
    assert r_sq_ch["hydrodynamic_legs_kn"] == pytest.approx(r_sq["hydrodynamic_legs_kn"], rel=1e-4)
    # Circular piles (cd=1.2) vs square columns (cd=2.0): exact 0.6 ratio
    assert r_circ["hydrodynamic_legs_kn"] == pytest.approx(0.6 * r_sq["hydrodynamic_legs_kn"], rel=1e-4)


def test_surge_breaking_wave_and_debris_toggles():
    b = Building(width=20, depth=16, height=12)
    base = solve_surge(generate_mesh(b), b, Surge(depth_m=3.0))
    extreme = solve_surge(
        generate_mesh(b),
        b,
        Surge(depth_m=3.0, include_breaking_wave=True, include_debris=True),
    )
    assert extreme["base_shear_kn"] == pytest.approx(
        base["base_shear_kn"] + base["breaking_wave_kn"] + base["debris_impact_kn"], rel=1e-3
    )
    assert extreme["overturning_moment_kn_m"] > base["overturning_moment_kn_m"]


def test_surge_360_degree_directionality():
    b = Building(width=30, depth=10, height=12)
    mesh = generate_mesh(b)
    r0 = solve_surge(mesh, b, Surge(depth_m=2.0, angle_deg=0))
    r90 = solve_surge(mesh, b, Surge(depth_m=2.0, angle_deg=90))
    assert r0["projected_width_m"] == pytest.approx(30.0, rel=1e-3)
    assert r90["projected_width_m"] == pytest.approx(10.0, rel=1e-3)
    assert r0["base_shear_kn"] == pytest.approx(3.0 * r90["base_shear_kn"], rel=1e-3)
    assert r0["force_vector_kn"][0] > 0 and abs(r0["force_vector_kn"][1]) < 1e-3
    assert r90["force_vector_kn"][1] > 0 and abs(r90["force_vector_kn"][0]) < 1e-3


def test_ssp_rk2_extreme_numerical_stability():
    # Extreme aspect ratio, maximum depth 30 m, maximum Froude 1.5, and tiny depth 1e-10 m
    for building, surge in [
        (Building(), Surge(depth_m=1e-10)),
        (Building(width=500, depth=1, height=10), Surge(depth_m=30, froude=1.5)),
        (Building(width=20, depth=16, height=12, stilt_height=2), Surge(depth_m=15, froude=1.5, angle_deg=45)),
    ]:
        res = solve_surge(generate_mesh(building), building, surge)
        depths = np.asarray(res["grid"]["depth_m"])
        assert np.isfinite(depths).all()
        assert depths.min() >= 0.0
        assert res["grid"]["solver_diagnostics"]["stable"] is True
        assert np.isfinite(res["overturning_moment_kn_m"])
