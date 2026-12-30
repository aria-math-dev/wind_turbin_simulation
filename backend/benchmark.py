"""Repeatable educational screening checks. Run python -m backend.benchmark."""
import json
import os
import platform
import sys
from math import ceil
from time import perf_counter

import numpy as np
import scipy

from .geometry import Building, generate_mesh
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, integrate_faces, solve_wind, surface_pressures


def measure():
    building = Building(width=20, depth=16, height=12, roof_type="flat")
    mesh = generate_mesh(building)
    wind = Wind(speed_m_s=44, terrain="coastal")
    glass = "annealed_6mm"
    solve_wind(mesh, building, wind, glass)  # warmup, excluded
    samples = []
    for _ in range(30):
        start = perf_counter()
        result = solve_wind(mesh, building, wind, glass)
        samples.append(perf_counter() - start)
    p95 = sorted(samples)[ceil(.95 * len(samples)) - 1]
    wall = np.where(mesh.face_normals[:, 0] < -.99, 2.0, 0.0)
    force, moment = integrate_faces(mesh, wall)
    surge = solve_surge(mesh, building, Surge(depth_m=2, froude=.7))
    diag = surge["grid"]["solver_diagnostics"]
    reference = {"hydrostatic_kn": 402.21, "hydrodynamic_base_shear_kn": 394.17,
                 "base_shear_kn": 796.38, "overturning_moment_kn_m": 662.31}
    errors = {k: abs(surge[k] / value - 1) for k, value in reference.items()}
    ten = Building(height=10, roof_type="flat")
    ten_mesh = generate_mesh(ten)
    pressure = {}
    for kmh, expected in zip([100, 150, 200, 250, 280, 300], [.463, 1.042, 1.852, 2.894, 3.630, 4.167]):
        load = surface_pressures(ten_mesh, ten, Wind(terrain="open", speed_m_s=kmh / 3.6), glass)
        corner = next(s for s in load["surfaces"] if s["zone"] == "roof_corner")
        value = abs(corner["pressure_kpa"]) / (.9 * (2.8 + (.7 if load["breached"] else .2)))
        pressure[kmh] = {"kpa": value, "relative_error": abs(value / expected - 1)}
    checks = {
        "pressure": max(row["relative_error"] for row in pressure.values()) <= .005,
        "wall_integration": abs(force[0] / 480 - 1) <= .01 and abs(moment[1] / 2880 - 1) <= .01,
        "surge": all(err <= (.01 if "moment" in k else .005) for k, err in errors.items()),
        "mass": diag["mass_balance_error"] < .01 and diag["stable"],
        "wind_p95": p95 < 2,
        "wind_convergence": result["solver_diagnostics"]["converged"],
    }
    return {
        "environment": {"os": platform.system(), "arch": platform.machine(), "python": platform.python_version(),
                        "numpy": np.__version__, "scipy": scipy.__version__,
                        "OPENBLAS_NUM_THREADS": os.environ.get("OPENBLAS_NUM_THREADS")},
        "case": {"building": building.model_dump(), "wind": wind.model_dump(), "glass": glass},
        "wind_p95_seconds": p95, "wind_samples_seconds": samples,
        "wind_diagnostics": result["solver_diagnostics"], "open_terrain_10m": pressure,
        "uniform_wall": {"force_kn": force.tolist(), "moment_kn_m": moment.tolist()},
        "surge": {k: surge[k] for k in reference}, "surge_relative_errors": errors,
        "water": diag, "checks": {k: bool(v) for k, v in checks.items()},
        "unverified": ["wind tunnel Cp", "grid refinement", "site loads and structural capacities"],
    }


if __name__ == "__main__":
    data = measure()
    print(json.dumps(data, indent=2, allow_nan=False))
    sys.exit(0 if all(data["checks"].values()) else 1)
