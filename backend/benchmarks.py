"""Engineering verification & validation (V&V) benchmark suite against IS 875, ASCE 7-22, and FEMA P-55."""

from __future__ import annotations

from datetime import datetime, timezone
from time import perf_counter
from typing import Any

import numpy as np

from .codes import CODES, PHYS
from .geometry import Building, generate_mesh
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, profile, solve_wind, surface_pressures


def _check(
    benchmark_id: str,
    name: str,
    standard: str,
    metric: str,
    expected: float,
    computed: float,
    rel_tol: float = 1e-3,
    abs_tol: float = 1e-6,
    notes: str = "",
) -> dict[str, Any]:
    abs_err = abs(computed - expected)
    rel_err = abs_err / max(abs(expected), 1e-12)
    passed = (abs_err <= abs_tol) or (rel_err <= rel_tol)
    return {
        "id": benchmark_id,
        "name": name,
        "standard": standard,
        "metric": metric,
        "expected": round(float(expected), 6),
        "computed": round(float(computed), 6),
        "abs_error": float(f"{abs_err:.3e}"),
        "rel_error": float(f"{rel_err:.3e}"),
        "rel_tolerance": rel_tol,
        "passed": bool(passed),
        "notes": notes,
    }


def run_benchmarks(include_flow_checks: bool = True) -> dict[str, Any]:
    """Run all engineering V&V benchmarks and return a structured verification report."""
    t0 = perf_counter()
    results: list[dict[str, Any]] = []

    # 1. IS 875 Part 3 Power-Law Wind Profile Benchmark (z = 50 m, Coastal terrain, V_ref = 50 m/s)
    z_test = 50.0
    v_ref = 50.0
    alpha_coastal = CODES["terrain_profiles"]["coastal"]["power_law_exponent_alpha"]
    expected_v50 = v_ref * (z_test / PHYS["reference_height_m"]) ** alpha_coastal
    computed_v50 = float(profile(np.array([z_test]), Wind(speed_m_s=v_ref, terrain="coastal"))[0])
    results.append(
        _check(
            "BM-01",
            "Boundary-Layer Velocity Profile (Coastal, z=50m)",
            "IS 875 (Part 3):2015 / ASCE 7-22",
            "V(50m) [m/s]",
            expected_v50,
            computed_v50,
            rel_tol=1e-6,
            notes="Power-law exponent alpha=0.087 for Exposure D / Terrain Cat 1.",
        )
    )

    # 2. IS 875 Roof Corner Suction Benchmark (Enclosed & Post-Breach)
    b10 = Building(width=20, depth=16, height=10)
    m10 = generate_mesh(b10)
    res_40 = surface_pressures(m10, b10, Wind(speed_m_s=40.0, terrain="coastal"), "annealed_6mm")
    suction_40 = -min(s["pressure_kpa"] for s in res_40["surfaces"] if s["zone"].startswith("roof"))
    # Cp_corner = -2.8, Cpi = +0.2 => net coeff = -3.0, q = 0.6 * 40^2 * 0.9 / 1000
    expected_suction_40 = 3.0 * 0.6 * (40.0**2) * 0.9 / 1000.0
    results.append(
        _check(
            "BM-02",
            "Flat Roof Corner Peak Suction (Enclosed, V=40 m/s)",
            "IS 875 (Part 3):2015",
            "Peak roof suction [kPa]",
            expected_suction_40,
            suction_40,
            rel_tol=1e-5,
            notes="Zone 3 corner Cp=-2.8 with enclosed Cpi=+0.2 and cyclonic Kd*Ka*Kc=0.90.",
        )
    )

    res_75 = surface_pressures(m10, b10, Wind(speed_m_s=75.0, terrain="coastal"), "annealed_6mm")
    suction_75 = -min(s["pressure_kpa"] for s in res_75["surfaces"] if s["zone"].startswith("roof"))
    expected_suction_75 = 3.5 * 0.6 * (75.0**2) * 0.9 / 1000.0
    results.append(
        _check(
            "BM-03",
            "Post-Breach Roof Corner Suction Amplification (V=75 m/s)",
            "IS 875 (Part 3):2015",
            "Post-breach roof suction [kPa]",
            expected_suction_75,
            suction_75,
            rel_tol=1e-5,
            notes="Dominant windward glazing breach shifts Cpi from +0.20 to +0.70.",
        )
    )

    # 3. 360-Degree Rotational Invariance Benchmark (Square Building)
    sq = Building(width=20, depth=20, height=12)
    sq_mesh = generate_mesh(sq)
    moments = []
    suctions = []
    for deg in (0.0, 90.0, 180.0, 270.0):
        r = surface_pressures(sq_mesh, sq, Wind(speed_m_s=44.0, direction_deg=deg), "annealed_6mm")
        moments.append(r["overturning"]["total_overturning_moment_kn_m"])
        suctions.append(-min(s["pressure_kpa"] for s in r["surfaces"] if s["zone"].startswith("roof")))
    max_moment_spread = max(moments) - min(moments)
    results.append(
        _check(
            "BM-04",
            "360-Degree Rotational Invariance (0/90/180/270 deg)",
            "Computational Wind Engineering V&V",
            "Overturning moment spread [kN*m]",
            0.0,
            max_moment_spread,
            rel_tol=1e-4,
            abs_tol=1e-2,
            notes=f"Square 20x20x12m building moments across 4 cardinal angles: {moments}.",
        )
    )

    # 4. Analytical Hydrostatic Force & Overturning Moment Benchmark (FEMA P-55)
    b_surge = Building(width=20, depth=16, height=12, stilt_height=0)
    m_surge = generate_mesh(b_surge)
    ds = 3.0
    s_res = solve_surge(m_surge, b_surge, Surge(depth_m=ds, froude=0.7))
    gamma_w = PHYS["seawater_density_kg_m3"] * PHYS["gravity_m_s2"] / 1000.0
    expected_f_hs = 0.5 * gamma_w * (ds**2) * b_surge.width
    expected_m_hs = (1.0 / 6.0) * gamma_w * (ds**3) * b_surge.width
    results.append(
        _check(
            "BM-05",
            "Hydrostatic Lateral Wall Force (d_s=3.0m, B=20m)",
            "FEMA P-55 / ASCE 7 Ch. 5",
            "Hydrostatic force [kN]",
            expected_f_hs,
            s_res["hydrostatic_kn"],
            rel_tol=1e-5,
            notes="F_hs = 0.5 * rho_w * g * d_s^2 * B.",
        )
    )
    results.append(
        _check(
            "BM-06",
            "Hydrostatic Overturning Moment About Grade (d_s=3.0m)",
            "FEMA P-55 / ASCE 7 Ch. 5",
            "Hydrostatic overturning moment [kN*m]",
            expected_m_hs,
            s_res["overturning"]["hydrostatic_moment_kn_m"],
            rel_tol=1e-4,
            notes="M_hs = (1/6) * rho_w * g * d_s^3 * B (lever arm = d_s / 3).",
        )
    )

    # 5. Aerodynamic Mitigation Multiplier Benchmark (10% Corner Chamfer)
    b_sharp = Building(width=20, depth=16, height=12, corner_chamfer=0)
    b_chamf = Building(width=20, depth=16, height=12, corner_chamfer=2)
    s_sharp = -min(
        s["pressure_kpa"]
        for s in surface_pressures(generate_mesh(b_sharp), b_sharp, Wind(speed_m_s=44), "annealed_6mm")["surfaces"]
        if s["zone"].startswith("roof")
    )
    s_chamf = -min(
        s["pressure_kpa"]
        for s in surface_pressures(generate_mesh(b_chamf), b_chamf, Wind(speed_m_s=44), "annealed_6mm")["surfaces"]
        if s["zone"].startswith("roof")
    )
    results.append(
        _check(
            "BM-07",
            "10% Corner Chamfer Roof Suction Mitigation Ratio",
            "IS 875 / Physics Spec Sec. 6",
            "Chamfered / Sharp suction ratio [-]",
            0.80,
            s_chamf / s_sharp,
            rel_tol=1e-4,
            notes="c/B = 0.10 reduces corner suction multiplier to m_C = 0.80.",
        )
    )

    # 6. Elevated Stilts Hydrostatic Elimination Benchmark
    b_stilt = Building(width=20, depth=16, height=12, stilt_height=4.0)
    s_stilt = solve_surge(generate_mesh(b_stilt), b_stilt, Surge(depth_m=3.0, froude=0.7))
    results.append(
        _check(
            "BM-08",
            "Elevated Stilts Hydrostatic Wall Elimination (h_stilt > d_s)",
            "FEMA P-55 Coastal Elevation",
            "Hydrostatic wall force [kN]",
            0.0,
            s_stilt["hydrostatic_kn"],
            abs_tol=1e-9,
            notes="Open stilts above surge stillwater level eliminate unbalanced wall hydrostatic force.",
        )
    )

    if include_flow_checks:
        # 7. 3D Potential Flow Jacobi-PCG Convergence & Mass Conservation Benchmark
        w_full = solve_wind(m_surge, b_surge, Wind(speed_m_s=44.0, direction_deg=35.0), "annealed_6mm")
        rel_res = float(w_full["solver"]["relative_residual"])
        results.append(
            _check(
                "BM-09",
                "3D Jacobi-PCG Potential Solver Convergence (35 deg oblique wind)",
                "Numerical CFD Verification",
                "Relative L2 residual [-]",
                0.0,
                rel_res,
                abs_tol=1e-4,
                notes=f"Converged={w_full['solver']['converged']} in {w_full['solver']['iterations']} CG iterations.",
            )
        )

        # 8. Shallow-Water HLL + SSP-RK2 Run-up & Stability Benchmark
        depths = np.array(s_res["grid"]["depth_m"])
        stagnation_head = s_res["approach_speed_m_s"] ** 2 / (2.0 * PHYS["gravity_m_s2"])
        max_runup = float(depths.max()) - ds
        # Physical run-up must be strictly positive (>0) and bounded (< 3 * stagnation head).
        runup_valid = 1.0 if (0.0 < max_runup < 3.0 * stagnation_head) else 0.0
        results.append(
            _check(
                "BM-10",
                "2D Shallow-Water HLL + SSP-RK2 Bow-Wave Run-up Bound",
                "Shallow-Water Numerical Verification",
                "Physical run-up indicator (1=pass)",
                1.0,
                runup_valid,
                abs_tol=1e-9,
                notes=f"Observed run-up={max_runup:.3f}m vs velocity head v^2/(2g)={stagnation_head:.3f}m.",
            )
        )

    passed_count = sum(1 for r in results if r["passed"])
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_benchmarks": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "all_passed": passed_count == len(results),
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        "benchmarks": results,
    }
