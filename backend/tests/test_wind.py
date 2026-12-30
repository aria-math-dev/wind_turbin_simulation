from base64 import b64encode
from time import perf_counter

import numpy as np
import pytest

from backend.geometry import Building, Upload, generate_mesh, load_mesh, solid_grid
from backend.wind_solver import Wind, profile, solve_wind, surface_pressures, sweep_wind_360

GLASS = "annealed_6mm"


def loads(building, speed=44, terrain="coastal", angle_deg=0.0, standard="is875"):
    wind = Wind(speed_m_s=speed, terrain=terrain, angle_deg=angle_deg, standard=standard)
    return surface_pressures(generate_mesh(building), building, wind, GLASS)


def suction(result):
    return -min(p["pressure_kpa"] for p in result["surfaces"] if p["zone"].startswith("roof"))


@pytest.mark.parametrize("pitch", [0, 30])
def test_chamfer_lowers_peak_roof_suction_without_scaling_internal_cpi(pitch):
    sharp, cut = [Building(roof_pitch=pitch, corner_chamfer=c) for c in (0, 2)]
    assert generate_mesh(cut).volume < generate_mesh(sharp).volume
    s_sharp = suction(loads(sharp, terrain="open"))
    s_cut = suction(loads(cut, terrain="open"))
    assert 0 < s_cut < s_sharp
    # External Cp is scaled by 0.8 (10% chamfer) while internal Cpi (+0.2) remains unscaled.
    base_cp = 2.8 if pitch == 0 else 1.7
    expected_ratio = (base_cp * 0.8 + 0.2) / (base_cp + 0.2)
    assert s_cut == pytest.approx(expected_ratio * s_sharp, rel=1e-3)


def test_terrain_ordering_is875_and_asce7():
    z = np.array([0, 10, 30, 100, 500, 600])
    coastal = profile(z, Wind(speed_m_s=44, terrain="coastal"))
    open_t = profile(z, Wind(speed_m_s=44, terrain="open"))
    urban = profile(z, Wind(speed_m_s=44, terrain="urban"))

    # Physical ordering: coastal > open > urban across boundary layer heights
    assert coastal[1] > open_t[1] > urban[1]
    assert coastal[2] > open_t[2] > urban[2]
    assert open_t[1] == pytest.approx(44.0)
    assert coastal[1] == pytest.approx(44.0 * 1.05)
    assert urban[1] == pytest.approx(44.0 * 0.80)
    for speeds in (coastal, open_t, urban):
        assert speeds[0] < speeds[1] < speeds[3] < speeds[4] == speeds[5]

    # ASCE 7-22 mode preserves coastal (Exp D) > open (Exp C) > urban (Exp B)
    c_asce = profile(20.0, Wind(speed_m_s=44, terrain="coastal", standard="asce7"))
    o_asce = profile(20.0, Wind(speed_m_s=44, terrain="open", standard="asce7"))
    u_asce = profile(20.0, Wind(speed_m_s=44, terrain="urban", standard="asce7"))
    assert c_asce > o_asce > u_asce > 0

    result = loads(Building(height=60), speed=30)
    by_zone = {s["zone"]: s for s in result["surfaces"]}
    assert by_zone["wall_corner"]["cp"] == -2.0
    assert by_zone["windward"]["pressure_kpa"] > 0


def test_breach_and_pressure_units():
    b = Building(height=10)
    # Open terrain (k2(10)=1.0): Cp_corner = -2.8, Cpi = +0.2 => net = -3.0 * 0.6 * 40^2 * 0.9 / 1000
    assert suction(loads(b, 40, terrain="open")) == pytest.approx(3.0 * 0.6 * 40**2 * 0.9 / 1000, rel=1e-3)
    # Coastal terrain (k2(10)=1.05): higher pressure by 1.05^2
    assert suction(loads(b, 40, terrain="coastal")) == pytest.approx(
        3.0 * 0.6 * (40 * 1.05) ** 2 * 0.9 / 1000, rel=1e-3
    )
    breached_open = loads(b, 75, terrain="open")
    assert breached_open["breached"]
    assert suction(breached_open) == pytest.approx(3.5 * 0.6 * 75**2 * 0.9 / 1000, rel=1e-3)
    assert suction(loads(b, 0)) == 0


def test_360_degree_rotational_symmetry_and_directionality():
    # Square prism: 0, 90, 180, 270 deg must yield identical magnitudes & rotated force vectors
    sq = Building(width=16, depth=16, height=12)
    mesh_sq = generate_mesh(sq)
    res0 = surface_pressures(mesh_sq, sq, Wind(speed_m_s=44, angle_deg=0), GLASS)
    res90 = surface_pressures(mesh_sq, sq, Wind(speed_m_s=44, angle_deg=90), GLASS)
    res180 = surface_pressures(mesh_sq, sq, Wind(speed_m_s=44, angle_deg=180), GLASS)
    res270 = surface_pressures(mesh_sq, sq, Wind(speed_m_s=44, angle_deg=270), GLASS)

    for res in (res90, res180, res270):
        assert res["peak_suction_kpa"] == pytest.approx(res0["peak_suction_kpa"], rel=1e-3)
        assert res["base_shear_kn"] == pytest.approx(res0["base_shear_kn"], rel=1e-3)
        assert res["overturning_moment_kn_m"] == pytest.approx(res0["overturning_moment_kn_m"], rel=1e-3)

    # Check 3D force vector points along wind direction (+x at 0 deg, +y at 90 deg, -x at 180 deg)
    assert res0["force_vector_kn"][0] > 0 and abs(res0["force_vector_kn"][1]) < 1e-2
    assert res90["force_vector_kn"][1] > 0 and abs(res90["force_vector_kn"][0]) < 1e-2
    assert res180["force_vector_kn"][0] < 0 and abs(res180["force_vector_kn"][1]) < 1e-2

    # Rectangular building: broadside (0 deg, hitting width=30) yields higher shear & moment than end-on (90 deg, hitting depth=10)
    rect = Building(width=30, depth=10, height=12)
    mesh_rect = generate_mesh(rect)
    broad = surface_pressures(mesh_rect, rect, Wind(speed_m_s=44, angle_deg=0), GLASS)
    endon = surface_pressures(mesh_rect, rect, Wind(speed_m_s=44, angle_deg=90), GLASS)
    assert broad["base_shear_kn"] > 1.5 * endon["base_shear_kn"]
    assert broad["overturning_moment_kn_m"] > 1.5 * endon["overturning_moment_kn_m"]

    # Overturning moment lever arm check & stilt elevation increases moment arm
    assert 0.4 * rect.height < broad["moment_lever_arm_m"] < 1.5 * rect.height
    elevated = Building(width=30, depth=10, height=12, stilt_height=4)
    broad_el = surface_pressures(generate_mesh(elevated), elevated, Wind(speed_m_s=44, angle_deg=0), GLASS)
    assert broad_el["moment_lever_arm_m"] > broad["moment_lever_arm_m"]


def test_360_wind_sweep():
    b = Building(width=26, depth=12, height=14, roof_pitch=20)
    mesh = generate_mesh(b)
    sweep = sweep_wind_360(mesh, b, Wind(speed_m_s=44, terrain="coastal"), GLASS, step_deg=45.0)
    assert sweep["count"] == 8
    assert len(sweep["directions"]) == 8
    assert sweep["max_base_shear_kn"] > 0
    assert sweep["max_overturning_moment_kn_m"] > 0
    assert sweep["critical_angle_shear_deg"] in {0.0, 45.0, 135.0, 180.0, 225.0, 315.0}


def test_roof_types_no_double_counting():
    flat = Building(roof_pitch=0, roof_type="flat")
    parapet = Building(roof_pitch=0, roof_type="flat_parapet")
    gable30 = Building(roof_pitch=30, roof_type="gable")
    hip30 = Building(roof_pitch=30, roof_type="hip")

    s_flat = suction(loads(flat, terrain="open"))
    s_parapet = suction(loads(parapet, terrain="open"))
    s_gable = suction(loads(gable30, terrain="open"))
    s_hip = suction(loads(hip30, terrain="open"))

    assert s_parapet < s_flat
    assert s_hip < s_gable < s_flat


@pytest.mark.parametrize("fmt", ["obj", "stl"])
def test_mesh_roundtrip(fmt):
    b = Building(corner_chamfer=2, roof_pitch=30, taper_ratio=0.25, stilt_height=3)
    mesh = generate_mesh(b)
    assert mesh.is_volume
    data = mesh.export(file_type=fmt)
    if isinstance(data, str):
        data = data.encode()
    restored, bounds = load_mesh(Upload(format=fmt, data_base64=b64encode(data).decode()))
    assert restored.volume == pytest.approx(mesh.volume, rel=1e-5)
    assert bounds.width == pytest.approx(b.width)
    occupied = solid_grid(mesh, np.array([-12, 0, 12]), np.array([-1, 0, 1]), np.array([1, 6, 40]))
    assert occupied[1, 1].tolist() == [False, True, False]


def test_full_grid_runtime_sor_convergence_and_wake():
    b, wind = Building(), Wind(angle_deg=0)
    mesh = generate_mesh(b)
    start = perf_counter()
    result = solve_wind(mesh, b, wind, GLASS)
    elapsed = perf_counter() - start
    print(f"Wind runtime {elapsed:.4f} s")
    assert elapsed < 2.0
    assert result["grid_shape"] == [48, 32, 32]
    diag = result["solver_diagnostics"]
    assert diag["method"] == "jacobi_pcg"
    assert diag["converged"] is True
    assert diag["relative_residual"] < 1e-3
    assert diag["max_divergence_1_s"] < 1e-2

    x, y, z, u, v, w = np.array(result["vectors"]).T
    assert np.isfinite(result["vectors"]).all()
    assert np.any(abs(v) > 0.1) and np.any(abs(w) > 0.1)
    wake = (x > 8) & (x < 15) & (abs(y) < 4) & (z < 8)
    assert np.mean(u[wake]) < np.mean(profile(z[wake], wind))
    assert not np.any((abs(x) < 8) & (abs(y) < 10) & (z < 12))

    # Flow at 90 deg rotates bulk velocity cleanly to +y
    res90 = solve_wind(mesh, b, Wind(angle_deg=90), GLASS)
    _, _, _, u90, v90, _ = np.array(res90["vectors"]).T
    assert np.mean(v90) > 20.0
    assert abs(np.mean(u90)) < 5.0


def test_upwash_and_pitched_roof_envelope():
    b, wind = Building(), Wind()
    x, y, z, u, v, w = np.array(solve_wind(generate_mesh(b), b, wind, GLASS)["vectors"]).T
    upstream = (x > -14) & (x < -8) & (abs(y) < 4) & (z > 4) & (z < 12)
    assert np.mean(w[upstream]) > 0
    side_pos = (x > -14) & (x < -8) & (y > 4) & (y < 12) & (z < 10)
    assert np.mean(v[side_pos]) > 0
    for pitch, expected_cp in ((36, 0.28), (45, 0.4)):
        res = loads(Building(roof_pitch=pitch), speed=44)
        by_zone = {s["zone"]: s for s in res["surfaces"]}
        assert by_zone["roof_edge"]["cp"] == pytest.approx(expected_cp)
        assert by_zone["roof_edge"]["pressure_kpa"] > 0
