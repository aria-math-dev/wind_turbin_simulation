from base64 import b64encode
from time import perf_counter

import numpy as np
import pytest

from backend.geometry import Building, Upload, generate_mesh, load_mesh, solid_grid
from backend.wind_solver import Wind, profile, solve_wind, surface_pressures

GLASS = "annealed_6mm"


def loads(building, speed=44):
    return surface_pressures(generate_mesh(building), building, Wind(speed_m_s=speed), GLASS)


def suction(result):
    return -min(p["pressure_kpa"] for p in result["surfaces"] if p["zone"].startswith("roof"))


@pytest.mark.parametrize("pitch", [0, 30])
def test_chamfer_lowers_peak_roof_suction(pitch):
    sharp, cut = [Building(roof_pitch=pitch, corner_chamfer=c) for c in (0, 2)]
    assert generate_mesh(cut).volume < generate_mesh(sharp).volume
    assert 0 < suction(loads(cut)) < suction(loads(sharp))
    assert suction(loads(cut)) == pytest.approx(0.8 * suction(loads(sharp)))


def test_terrain_and_tall_wall():
    z = np.array([0, 10, 100, 500, 600])
    for terrain in ("urban", "coastal", "open"):
        speeds = profile(z, Wind(terrain=terrain))
        assert speeds[0] < speeds[1] == 44
        assert speeds[1] < speeds[2] < speeds[3] == speeds[4]
    result = loads(Building(height=60), speed=30)
    by_zone = {s["zone"]: s for s in result["surfaces"]}
    assert by_zone["wall_corner"]["cp"] == -2
    assert by_zone["windward"]["pressure_kpa"] > 0


def test_breach_and_pressure_units():
    b = Building(height=10)
    assert suction(loads(b, 40)) == pytest.approx(3 * 0.6 * 40**2 * 0.9 / 1000)
    assert loads(b, 75)["breached"]
    assert suction(loads(b, 75)) == pytest.approx(3.5 * 0.6 * 75**2 * 0.9 / 1000)
    assert suction(loads(b, 0)) == 0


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


def test_full_grid_runtime_and_wake():
    b, wind = Building(), Wind()
    mesh = generate_mesh(b)
    start = perf_counter()
    result = solve_wind(mesh, b, wind, GLASS)
    elapsed = perf_counter() - start
    print(f"Wind runtime {elapsed:.4f} s")
    assert elapsed < 2
    assert result["grid_shape"] == [48, 32, 32]
    x, y, z, u, v, w = np.array(result["vectors"]).T
    assert np.isfinite(result["vectors"]).all()
    assert np.any(abs(v) > 0.1) and np.any(abs(w) > 0.1)
    wake = (x > 8) & (x < 15) & (abs(y) < 4) & (z < 8)
    assert np.mean(u[wake]) < np.mean(profile(z[wake], wind))
    assert not np.any((abs(x) < 8) & (abs(y) < 10) & (z < 12))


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

